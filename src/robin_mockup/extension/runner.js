const BASE = "http://127.0.0.1:18791";
const client = crypto.randomUUID();
let token = "", connected = false, enabled = false, busy = false, lastHeartbeat = 0;
let heartbeatBusy = false, failures = 0;
let report = {status: "尚未连接", task: "在桌面工具中开始队列", logs: []};
async function publish() { await chrome.storage.local.set({robinReport: report}); }
function setStatus(status) { report.status = status; return publish(); }
async function bounded(promise, message, ms = 15000) {
  let timer;
  try { return await Promise.race([promise, new Promise((_, reject) => { timer = setTimeout(() => reject(Error(message)), ms); })]); }
  finally { clearTimeout(timer); }
}
const sleep = ms => new Promise(resolve => setTimeout(resolve, ms));
async function injectAdapter(tabId) {
  await bounded(chrome.scripting.executeScript({target: {tabId}, files: ["content.js"]}), "无法连接对话页，请确认扩展允许访问 chatgpt.com");
}
function chatId(value) {
  const url = new URL(value);
  const match = url.pathname.match(/^(?:\/g\/[^/]+)?\/c\/([a-f0-9-]+)\/?$/i);
  if (url.origin !== "https://chatgpt.com" || !match) throw Error("请填写 ChatGPT 对话链接，地址中需要包含 /c/对话ID");
  return match[1];
}
function log(text) {
  report.task = text;
  report.logs.unshift(new Date().toLocaleTimeString() + " " + text);
  report.logs = report.logs.slice(0, 100);
  void publish();
}
async function api(path, data = {}) {
  const response = await fetch(BASE + path, {method: "POST", headers: {
    "Content-Type": "application/json", "Authorization": "Bearer " + token
  }, body: JSON.stringify({client, ...data}), signal: AbortSignal.timeout(path === "/result" ? 45000 : 10000)});
  const value = await response.json();
  if (!response.ok) throw Error(value.error || `连接失败 ${response.status}`);
  return value;
}
function guard() {
  if (!connected || !enabled || Date.now() - lastHeartbeat > 12000) throw Error("任务已暂停或桌面连接中断；点击桌面“开始 / 继续”恢复");
}
async function page(tabId, command, extra = {}) {
  guard();
  const response = await bounded(chrome.tabs.sendMessage(tabId, {robin: true, command, ...extra}), "ChatGPT 页面操作超时：" + command, command === "image" ? 50000 : 15000);
  if (!response?.ok) throw Error(response?.error || "ChatGPT 页面未响应，请刷新任务页后继续");
  return response.value;
}
async function until(tabId, predicate, seconds, description, extra = {}) {
  const deadline = Date.now() + seconds * 1000;
  while (Date.now() < deadline) {
    guard();
    let state;
    try { state = await page(tabId, "snapshot", extra); }
    catch (error) {
      guard();
      // Navigation can temporarily remove the content script. Only read retries are automatic.
      if (!/Receiving end does not exist|message port closed|Could not establish connection|context invalidated|未响应/i.test(error.message)) throw error;
    }
    if (state?.error) throw Error(state.error);
    if (state && predicate(state)) return state;
    await sleep(1200);
  }
  throw Error(description + "超时；检查任务页面后点击继续");
}
async function event(job, action, extra = {}) {
  return api("/event", {job: job.id, action, ...extra});
}
async function update(job, phase, message, extra = {}) {
  guard();
  await event(job, "update", {phase, message, ...extra});
  Object.assign(job, {phase}, extra);
  log(job.design.name + " · " + message);
}
async function openTask(job, resume) {
  const target = resume && job.url ? job.url : job.project;
  const id = chatId(target);
  const tabs = await bounded(chrome.tabs.query({url: "https://chatgpt.com/*"}), "读取对话标签页超时");
  let tab = tabs.find(tab => { try { return chatId(tab.url) === id; } catch (_) { return false; } });
  if (tab) {
    await injectAdapter(tab.id);
    await bounded(chrome.tabs.update(tab.id, {active: true}), "激活对话标签页超时");
  } else {
    tab = await bounded(chrome.tabs.create({url: "about:blank", active: true}), "Edge 新建标签页超时");
    await sleep(250);
    guard();
    await bounded(chrome.tabs.update(tab.id, {url: target}), "打开提供的对话链接超时");
  }
  await event(job, "update", {tab_id: tab.id, url: target, message: "已打开指定对话，等待输入框"});
  job.tab_id = tab.id;
  return tab.id;
}
async function downloadImage(tabId, src, turnId) {
  const result = await page(tabId, "image", {src, turnId});
  if (result.data) return result.data;
  const url = new URL(result.remote);
  if (url.protocol !== "https:" || !(url.hostname === "oaiusercontent.com" || url.hostname.endsWith(".oaiusercontent.com"))) {
    throw Error("图片使用了尚未支持的下载域名，请在原对话手动下载并反馈页面");
  }
  const response = await fetch(url.href, {signal: AbortSignal.timeout(45000)});
  if (!response.ok) throw Error(`图片下载失败：${response.status}`);
  const blob = await response.blob();
  if (!blob.type.startsWith("image/") || blob.size > 40 * 1024 * 1024) throw Error("下载内容不是图片或超过 40 MB");
  const bytes = new Uint8Array(await blob.arrayBuffer());
  let text = "";
  for (let offset = 0; offset < bytes.length; offset += 16384) text += String.fromCharCode(...bytes.subarray(offset, offset + 16384));
  return btoa(text);
}
async function run(job) {
  const resume = ["submitting", "waiting", "downloading"].includes(job.phase);
  const tabId = await openTask(job, resume);
  await until(tabId, state => state.editor && (resume || !state.busy), 120, "等待对话输入框（需已登录）");
  if (!resume) {
    let state = await page(tabId, "snapshot");
    if (state.draft || state.attachments || state.busy) throw Error(`对话中留有草稿或 ${state.attachments} 张附件，或仍在生成。尚未发送的任务请先清空输入框及附件，再点击继续`);
    // Let initial conversation history finish rendering before recording its boundary.
    await sleep(1500);
    const settled = await page(tabId, "snapshot");
    if (settled.latestUserId !== state.latestUserId || settled.users !== state.users) throw Error("对话历史仍在加载，请稍后继续");
    if (state.users && !state.latestUserId) throw Error("无法确定已有消息的边界，请刷新对话后继续");
    job.baseline = {user_count: state.users, last_user_id: state.latestUserId};
    await update(job, "uploading", "先上传设计图，再逐张上传全部样机");
    for (let i = 0; i <= job.mockups.length; i++) {
      guard();
      const file = await api("/asset", {job: job.id, index: i});
      let uploaded = await page(tabId, "upload", {file});
      if (uploaded.needsMenu) {
        await sleep(700);
        uploaded = await page(tabId, "upload", {file});
        if (uploaded.needsMenu) throw Error("请手动展开上传文件菜单后继续");
      }
      try {
        await until(tabId, s => s.attachments === i + 1 && !s.busy, 180, `上传第 ${i + 1} 张图片`);
      } catch (error) {
        let detail = "";
        try {
          const diagnostic = await page(tabId, "snapshot");
          detail = `；页面识别到 ${diagnostic.attachments} 张附件、${diagnostic.composerFileInputs} 个输入框内文件控件、${diagnostic.fileInputs} 个页面文件控件`;
        } catch (_) { /* keep the original timeout when diagnostics are unavailable */ }
        throw Error(error.message + detail);
      }
      await update(job, "uploading", `已上传 ${i + 1} / ${job.mockups.length + 1} 张图片`);
    }
    await page(tabId, "fill", {prompt: job.prompt});
    await until(tabId, s => s.send && !s.busy && s.attachments === job.mockups.length + 1, 180, "等待全部附件就绪");
    // Persist the send intent BEFORE clicking. Recovery never blindly sends again.
    await update(job, "submitting", "准备发送；已记录本条消息的位置", {baseline: job.baseline});
    try { await page(tabId, "send", {expected: job.mockups.length + 1, baseline: job.baseline, prompt: job.prompt}); }
    catch (error) {
      if (!/message port closed|Receiving end does not exist|context invalidated/i.test(error.message)) throw error;
    }
  }
  if (!job.baseline && !job.sent_user_id) throw Error("缺少本条消息的位置记录，无法安全恢复；请重新生成选中项");
  const normalize = text => text.replace(/\s+/g, " ").trim();
  function findTurn(state) {
    if (job.sent_user_id) return state.userTurns.find(turn => turn.id === job.sent_user_id);
    const before = job.baseline.last_user_id;
    const index = before ? state.userTurns.findIndex(turn => turn.id === before) : -1;
    if (index >= 0) return state.userTurns[index + 1];
    // 0.1.3/0.1.4 did not recognize ChatGPT's conversation-turn markup and
    // persisted user_count=0. Recover the already-sent request by selecting
    // the most recent matching prompt; never click Send again on this path.
    if (!before && job.baseline.user_count === 0) {
      const matching = [...state.userTurns].reverse().find(turn => turn.id && normalize(turn.text).includes(normalize(job.prompt)));
      return matching || state.userTurns[0];
    }
    if (!before && state.userTurns.length > job.baseline.user_count) return state.userTurns[job.baseline.user_count];
    return null;
  }
  const state = await until(tabId, s => !!findTurn(s), 120, "确认本条消息已发送");
  const sent = findTurn(state);
  if (!sent.id || !normalize(sent.text).includes(normalize(job.prompt))) throw Error("新增消息与任务不一致，已停止以免保存其他回复的图片");
  job.sent_user_id = sent.id;
  await update(job, "waiting", "正在等待本条消息的生成图片", {url: state.url, tab_id: tabId, sent_user_id: sent.id});
  let signature = "", stableAt = Date.now(), finalImages = [];
  const deadline = Date.now() + job.timeout * 1000;
  while (Date.now() < deadline) {
    guard();
    const current = await until(tabId, () => true, 30, "读取本条回复的生成进度", {turnId: job.sent_user_id});
    const next = JSON.stringify(current.images.map(img => [img.src, img.width, img.height]));
    if (next !== signature || current.busy) { signature = next; stableAt = Date.now(); }
    const enough = !job.expected || current.images.length === job.expected;
    const stableFor = enough ? 20000 : 60000;
    if (current.images.length && !current.busy && Date.now() - stableAt >= stableFor) {
      finalImages = current.images; break;
    }
    await sleep(2000);
  }
  if (!finalImages.length) throw Error("等待生成超时，尚未发现完整图片。继续会检查原对话，不会重新发送");
  await update(job, "downloading", `正在保存 ${finalImages.length} 张生成图片`);
  for (let i = 0; i < finalImages.length; i++) {
    guard();
    let lastError;
    for (let retry = 0; retry < 3; retry++) {
      try {
        const data = await downloadImage(tabId, finalImages[i].src, job.sent_user_id);
        await api("/result", {job: job.id, index: i, data});
        lastError = null; break;
      } catch (error) { lastError = error; guard(); await sleep(1500 * (retry + 1)); }
    }
    if (lastError) throw lastError;
    log(`已保存 ${i + 1} / ${finalImages.length} 张图片`);
  }
  if (job.expected && finalImages.length !== job.expected) {
    throw Error(`已保存 ${finalImages.length} 张，但预期为 ${job.expected} 张。请检查是否为拼图、漏图或多图；已暂停后续任务`);
  }
  await event(job, "done", {count: finalImages.length, message: `完成，已保存 ${finalImages.length} 张图片`});
  log(job.design.name + " · 完成");
  // Leave completed conversations available for review.
  const end = Date.now() + job.delay * 1000;
  while (Date.now() < end) { guard(); await sleep(1000); }
}
async function heartbeat() {
  if (!connected || heartbeatBusy) return;
  heartbeatBusy = true;
  try {
    const state = await api("/heartbeat", {protocol: 7, version: chrome.runtime.getManifest().version});
    enabled = state.running; lastHeartbeat = Date.now(); failures = 0;
    await setStatus(enabled ? "已连接 · 后台队列运行中" : "已连接 · 等待桌面工具开始 / 继续");
    void tick();
  } catch (error) {
    enabled = false;
    failures++;
    await setStatus(error.message + "（正在重连）");
    if (failures >= 20) {
      connected = false;
      await setStatus("连接未恢复：请确认桌面工具已打开，再点击连接。" + error.message);
    }
  } finally { heartbeatBusy = false; }
}
async function tick() {
  if (!connected || !enabled || busy) return;
  busy = true;
  let job;
  try {
    job = (await api("/claim")).job;
    if (job) await run(job);
  } catch (error) {
    log(error.message);
    if (job) {
      try { await event(job, "attention", {message: error.message}); }
      catch (_) { /* Persistent submitting/waiting checkpoints remain recoverable. */ }
    }
  } finally { busy = false; }
}

chrome.runtime.onMessage.addListener((message, sender, respond) => {
  if (sender.id !== chrome.runtime.id || sender.url !== chrome.runtime.getURL("controller.html")) return;
  if (message.kind === "robin-connect") {
    (async () => {
      if (busy && message.token !== token) throw Error("任务运行中，请先暂停后更换连接码");
      token = String(message.token || "").trim();
      await chrome.storage.local.set({robinToken: token});
      connected = true; failures = 0;
      await heartbeat();
      return report;
    })().then(respond, error => respond({status: error.message}));
    return true;
  }
  if (message.kind === "robin-status") { respond(report); }
});
// Scheduling lives in the service worker, so a hidden/refreshed controller page
// cannot suspend a batch or claim another controller's ownership.
setInterval(heartbeat, 2000);
