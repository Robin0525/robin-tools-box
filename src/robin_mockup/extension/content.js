/* Page adapter: ordinary DOM controls only. No private ChatGPT API calls. */
(() => {
  const adapterVersion = "0.1.7";
  if (globalThis.__robinMockupAdapter?.version === adapterVersion) return;
  if (globalThis.__robinMockupAdapter?.listener) chrome.runtime.onMessage.removeListener(globalThis.__robinMockupAdapter.listener);
  const visible = el => !!el && el.getClientRects().length > 0;
  const label = el => [el.getAttribute("aria-label"), el.getAttribute("data-testid"), el.getAttribute("title"), el.textContent].filter(Boolean).join(" ");
  const editor = () => [...document.querySelectorAll('#prompt-textarea, [contenteditable="true"][role="textbox"], textarea[placeholder]')].find(visible);
  const composer = () => editor()?.closest('[data-type="unified-composer"]') || editor()?.closest("form") || editor()?.parentElement?.parentElement?.parentElement;
  const button = (regex, scope = document) => [...scope.querySelectorAll("button")].find(el => visible(el) && regex.test(label(el)));
  const sendButton = () => button(/^(?:.*\s)?(?:send-button|composer-submit-button|Send prompt|Send message|发送提示|发送消息|发送)(?:\s.*)?$/i, composer() || document) ||
    button(/^(?:.*\s)?(?:send-button|composer-submit-button|Send prompt|Send message|发送提示|发送消息|发送)(?:\s.*)?$/i);
  const stopButton = () => button(/stop-button|Stop generating|Stop streaming|停止生成|停止流式传输/i);
  const attachments = () => {
    const scope = composer();
    if (!scope) return [];
    const previews = [...scope.querySelectorAll(
      '[data-testid="file-thumbnail"], [data-testid^="file-thumbnail-"], [data-testid*="attachment-preview"], [data-testid*="file-preview"], [data-testid*="upload-preview"]'
    )].filter(visible);
    const outerPreviews = previews.filter(el => !previews.some(other => other !== el && other.contains(el)));
    if (outerPreviews.length) return outerPreviews;
    return [...scope.querySelectorAll("button")].filter(el => visible(el) &&
      /Remove|移除|删除附件|删除文件|移除文件|Remove file|Remove attachment|取消上传/i.test(label(el)));
  };
  function errorText() {
    if (!editor() && [...document.querySelectorAll("button")].some(el => visible(el) && /^(重试|Retry|Try again)$/i.test(el.textContent.trim()))) {
      return "ChatGPT 对话页面加载失败（只显示“重试”）。请先确认提供的会话链接在 Edge 中可以正常打开，再继续";
    }
    const alerts = [...document.querySelectorAll('[role="alert"], [data-testid="error-message"]')].map(e => e.innerText).join(" ");
    if (alerts.trim()) return alerts.trim().slice(0, 500);
    const text = document.body.innerText;
    const match = text.match(/(?:you(?:'ve| have) reached[^\n]{0,150}|达到[^\n]{0,90}(?:上限|限制)|上传失败[^\n]{0,90}|too many files[^\n]{0,100}|unable to upload[^\n]{0,100}|something went wrong[^\n]{0,100}|verify you are human|验证您是人类|验证你是人类)/i);
    return match?.[0] || "";
  }
  const turnContainers = () => [...new Set(document.querySelectorAll('[data-testid^="conversation-turn-"], article[data-turn-id]'))];
  function turnRole(el) {
    const marked = el.matches('[data-message-author-role], [data-turn]') ? el : el.querySelector('[data-message-author-role], [data-turn]');
    const explicit = marked?.getAttribute('data-message-author-role') || marked?.getAttribute('data-turn');
    if (explicit === 'user' || explicit === 'assistant') return explicit;
    const heading = [...el.querySelectorAll('h1,h2,h3,h4,h5,h6,[class*="sr-only"]')].map(node => node.textContent).join(' ');
    if (/\b(?:you|user) said\b|^(?:你|您|用户)说[：:]?/im.test(heading)) return 'user';
    if (/\b(?:chatgpt|assistant) said\b|^(?:chatgpt|助手)说[：:]?/im.test(heading)) return 'assistant';
    return null;
  }
  function roleNodes(role) {
    const result = [], seen = new Set();
    const add = el => {
      const container = el.closest('[data-testid^="conversation-turn-"], article[data-turn-id]') || el;
      if (!seen.has(container)) { seen.add(container); result.push(container); }
    };
    for (const el of document.querySelectorAll(`[data-message-author-role="${role}"], [data-turn="${role}"]`)) add(el);
    for (const el of turnContainers()) if (turnRole(el) === role) add(el);
    return result.sort((a, b) => a === b ? 0 : (a.compareDocumentPosition(b) & Node.DOCUMENT_POSITION_FOLLOWING ? -1 : 1));
  }
  const userNodes = () => roleNodes('user');
  const assistantNodes = () => roleNodes('assistant');
  const turnKey = el => el.getAttribute('data-message-id') || el.closest('[data-message-id]')?.getAttribute('data-message-id') ||
    el.getAttribute('data-turn-id') || el.closest('[data-turn-id]')?.getAttribute('data-turn-id') ||
    el.getAttribute('data-testid') || el.closest('[data-testid^="conversation-turn-"]')?.getAttribute('data-testid') || null;
  function generatedImages(turnId) {
    if (!turnId) return [];
    const users = userNodes();
    const index = users.findIndex(el => turnKey(el) === turnId);
    if (index < 0) throw Error("无法定位本条消息，历史可能尚未加载；请在对话中滚动到该条消息后继续");
    const start = users[index], end = users[index + 1];
    const belongs = el => !!(start.compareDocumentPosition(el) & Node.DOCUMENT_POSITION_FOLLOWING) && (!end || !!(el.compareDocumentPosition(end) & Node.DOCUMENT_POSITION_FOLLOWING));
    const assistants = assistantNodes().filter(belongs);
    const scopes = new Set(assistants.map(el => el.closest('article') || el));
    for (const card of document.querySelectorAll('[data-testid*="image-generation"], [data-testid*="generated-image"]')) {
      if (!users.some(user => user.contains(card)) && belongs(card)) scopes.add(card);
    }
    const seen = new Set(), images = [];
    for (const scope of scopes) for (const img of scope.querySelectorAll("img")) {
      if (users.some(user => user.contains(img))) continue;
      if (!img.complete || Math.min(img.naturalWidth, img.naturalHeight) < 256) continue;
      const src = img.currentSrc || img.src;
      if (!src || seen.has(src)) continue;
      seen.add(src);
      images.push({src, width: img.naturalWidth, height: img.naturalHeight, alt: img.alt});
    }
    return images;
  }
  function snapshot(turnId) {
    const scope = composer();
    const allFileInputs = [...document.querySelectorAll('input[type="file"]')];
    const busy = !!stopButton() || !!scope?.querySelector('[role="progressbar"], [aria-busy="true"]');
    return {version: adapterVersion, url: location.href, editor: !!editor(), draft: editorText().trim(), send: !!sendButton() && !sendButton().disabled,
      attachments: attachments().length, busy, error: errorText(), images: generatedImages(turnId),
      users: userNodes().length,
      latestUserId: userNodes().length ? turnKey(userNodes().at(-1)) : null,
      userTurns: userNodes().map(el => ({id: turnKey(el), text: el.innerText})),
      assistants: assistantNodes().length,
      turnCandidates: turnContainers().length,
      fileInputs: allFileInputs.length,
      composerFileInputs: scope ? scope.querySelectorAll('input[type="file"]').length : 0};
  }
  function upload(file) {
    if (!editor()) throw Error("未找到输入框，请先登录 ChatGPT 并打开提供的对话");
    const scope = composer();
    const localInputs = scope ? [...scope.querySelectorAll('input[type="file"]')].filter(input => !input.disabled) : [];
    const globalInputs = [...document.querySelectorAll('input[type="file"]')].filter(input => !input.disabled);
    const preferred = inputs => inputs.find(input => /image|\.png|\.jpg|\.jpeg|\.webp/i.test(input.accept)) ||
      inputs.find(input => input.multiple) || inputs[0];
    // Long conversations may contain unrelated upload controls in generated
    // image cards. The composer-local input must always win.
    let input = preferred(localInputs);
    if (!input) {
      const explicit = globalInputs.filter(candidate => /upload|composer|attach/i.test(
        [candidate.id, candidate.name, candidate.getAttribute('data-testid'), candidate.getAttribute('aria-label')].filter(Boolean).join(' ')
      ));
      input = preferred(explicit) || (globalInputs.length === 1 ? globalInputs[0] : null);
    }
    if (!input) {
      const add = button(/composer-plus-btn|Add photos|Add files|添加照片|添加文件|上传文件/i, scope || document) ||
        button(/composer-plus-btn|Add photos|Add files|添加照片|添加文件|上传文件/i);
      if (add) { add.click(); return {needsMenu: true}; }
      throw Error(`没有找到输入框区域的上传控件（页面共有 ${globalInputs.length} 个文件控件）；请在任务页面手动展开“添加照片和文件”，再继续`);
    }
    const bytes = Uint8Array.from(atob(file.data), c => c.charCodeAt(0));
    const transfer = new DataTransfer();
    transfer.items.add(new File([bytes], file.name, {type: file.mime || "image/png"}));
    input.files = transfer.files;
    if (input.files.length !== 1 || input.files[0].name !== file.name) throw Error("文件没有成功写入 ChatGPT 上传控件");
    // ChatGPT may clear/recreate the input synchronously when change is handled.
    // Verify assignment before handing the file to the page, then wait for its preview.
    input.dispatchEvent(new Event("change", {bubbles: true}));
    return {ok: true, local: localInputs.includes(input), accept: input.accept, multiple: input.multiple};
  }
  // innerText inserts visual paragraph spacing (e.g. p -> two newlines).
  // Read document paragraphs and hard breaks instead, without changing real text.
  const normalizePrompt = text => String(text).replace(/\r\n?/g, "\n").replace(/\u00a0/g, " ").trim();
  function editorText(el = editor()) {
    if (!el) return "";
    if (el.tagName === "TEXTAREA") return el.value;
    function read(node) {
      if (node.nodeType === Node.TEXT_NODE) return node.nodeValue;
      if (node.nodeType !== Node.ELEMENT_NODE) return "";
      if (node.tagName === "BR") return node.classList.contains("ProseMirror-trailingBreak") ? "" : "\n";
      const parts = []; let inline = "", hasInline = false;
      for (const child of node.childNodes) {
        if (child.nodeType === Node.ELEMENT_NODE && /^(P|DIV|LI|BLOCKQUOTE|PRE|H[1-6])$/.test(child.tagName)) {
          if (hasInline) { parts.push(inline); inline = ""; hasInline = false; }
          parts.push(read(child));
        } else { inline += read(child); hasInline = true; }
      }
      if (hasInline) parts.push(inline);
      return parts.join("\n");
    }
    return read(el);
  }
  async function fill(prompt) {
    const expected = normalizePrompt(prompt);
    const el = editor();
    if (!el) throw Error("未找到提示词输入框");
    el.focus();
    if (el.tagName === "TEXTAREA") {
      Object.getOwnPropertyDescriptor(HTMLTextAreaElement.prototype, "value").set.call(el, prompt.replace(/\r\n?/g, "\n"));
      el.dispatchEvent(new Event("input", {bubbles: true}));
    } else {
      const selection = getSelection(), range = document.createRange();
      range.selectNodeContents(el); selection.removeAllRanges(); selection.addRange(range);
      if (!document.execCommand("insertText", false, prompt.replace(/\r\n?/g, "\n"))) throw Error("输入框拒绝填写提示词");
      el.dispatchEvent(new InputEvent("input", {bubbles: true, inputType: "insertText", data: prompt}));
    }
    let matchedSince = null;
    const deadline = Date.now() + 3000;
    while (Date.now() < deadline) {
      await new Promise(resolve => setTimeout(resolve, 100));
      if (normalizePrompt(editorText()) === expected) {
        matchedSince ??= Date.now();
        if (Date.now() - matchedSince >= 500) return {ok: true};
      } else { matchedSince = null; }
    }
    const actual = normalizePrompt(editorText());
    let index = 0;
    while (index < Math.min(actual.length, expected.length) && actual[index] === expected[index]) index++;
    throw Error(`提示词校验失败：预期 ${expected.length} 字符，实际 ${actual.length} 字符，第 ${index + 1} 字符起不同；预期 ${JSON.stringify(expected.slice(index, index + 24))}，实际 ${JSON.stringify(actual.slice(index, index + 24))}。尚未发送`);
  }
  async function imageData(src, turnId) {
    if (!generatedImages(turnId).some(img => img.src === src)) throw Error("图片不属于当前助手回复");
    const url = new URL(src, location.href);
    if (!(url.origin === location.origin || (url.protocol === "blob:" && src.startsWith("blob:https://chatgpt.com/")) || url.protocol === "data:")) {
      return {remote: src};
    }
    const response = await fetch(src, {credentials: "include", signal: AbortSignal.timeout(45000)});
    if (!response.ok) throw Error(`图片读取失败：${response.status}`);
    const blob = await response.blob();
    if (!blob.type.startsWith("image/") || blob.size > 40 * 1024 * 1024) throw Error("返回内容不是图片或过大");
    const data = await new Promise((resolve, reject) => {
      const r = new FileReader(); r.onload = () => resolve(r.result.split(",")[1]); r.onerror = reject; r.readAsDataURL(blob);
    });
    return {data};
  }
  async function handle(message) {
    switch (message.command) {
      case "snapshot": return snapshot(message.turnId);
      case "upload": return upload(message.file);
      case "fill": return fill(message.prompt);
      case "send": {
        const state = snapshot();
        if (state.error || state.busy || !state.send || state.attachments !== message.expected) throw Error(state.error || "附件未全部上传，或发送按钮未就绪");
        if (!message.baseline || state.users !== message.baseline.user_count || state.latestUserId !== message.baseline.last_user_id) throw Error("对话消息已变化，拒绝重复发送或混入其他消息");
        if (!message.prompt || normalizePrompt(editorText()) !== normalizePrompt(message.prompt)) throw Error("发送前提示词已变化，已停止发送");
        sendButton().click(); return {ok: true};
      }
      case "image": return imageData(message.src, message.turnId);
      default: throw Error("未知页面操作");
    }
  }
  const listener = (message, sender, respond) => {
    if (sender.id !== chrome.runtime.id || message?.robin !== true) return;
    handle(message).then(value => respond({ok: true, value}), error => respond({ok: false, error: String(error.message || error)}));
    return true;
  };
  chrome.runtime.onMessage.addListener(listener);
  globalThis.__robinMockupAdapter = {version: adapterVersion, listener};
})();
