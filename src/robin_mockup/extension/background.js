importScripts("runner.js");

chrome.action.onClicked.addListener(async () => {
  const url = chrome.runtime.getURL("controller.html");
  const tabs = await chrome.tabs.query({});
  const existing = tabs.find(tab => tab.url === url);
  if (existing) await chrome.tabs.update(existing.id, {active: true});
  else await chrome.tabs.create({url});
});
