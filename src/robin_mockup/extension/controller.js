const $ = id => document.getElementById(id);
function render(report) {
  if (!report) return;
  $("status").textContent = report.status || "尚未连接";
  $("task").textContent = report.task || "在桌面工具中开始队列";
  $("log").textContent = (report.logs || []).join("\n");
}
async function connect() {
  $("connect").disabled = true;
  $("status").textContent = "正在连接桌面工具…";
  try {
    render(await chrome.runtime.sendMessage({kind: "robin-connect", token: $("token").value.trim()}));
  } catch (error) { $("status").textContent = "连接器后台未响应，请在扩展管理页重新加载扩展：" + error.message; }
  finally { $("connect").disabled = false; }
}
$("connect").addEventListener("click", connect);
chrome.storage.onChanged.addListener((changes, area) => {
  if (area === "local" && changes.robinReport) render(changes.robinReport.newValue);
});
chrome.storage.local.get(["robinToken", "robinReport"]).then(async value => {
  $("token").value = value.robinToken || "";
  render(value.robinReport);
  if (value.robinToken) await connect();
});
