// Every 15 minutes: open the usage page in a background tab, let read.js read it, close the tab.
const PAGE = "https://gemini.google.com/usage";
const APP = "http://127.0.0.1:8777/gemini-app";
let ourTab = null;

function badge(text, title) {
  chrome.action.setBadgeText({ text });
  chrome.action.setTitle({ title });
}

async function refresh() {
  if (ourTab !== null) return;
  if ((await chrome.windows.getAll({ windowTypes: ["normal"] })).length === 0) return;
  const id = (await chrome.tabs.create({ url: PAGE, active: false })).id;
  ourTab = id;
  setTimeout(() => {                       // never leave our tab behind, e.g. on a sign-in page
    if (ourTab === id) {
      closeOurs();
      badge("!", "Could not read Gemini usage. Are you signed in at gemini.google.com?");
    }
  }, 28000);
}

function closeOurs() {
  const id = ourTab;
  ourTab = null;
  if (id !== null) chrome.tabs.remove(id).catch(() => {});
}

async function send(msg) {
  if (!msg.current && !msg.weekly) {
    badge("!", "Gemini's usage page opened, but no limits were found on it.");
    return;
  }
  try {
    const r = await fetch(APP, {
      method: "POST",
      headers: { "Content-Type": "application/json", "X-Cooler-Screen": "1" },
      body: JSON.stringify({ current: msg.current, weekly: msg.weekly }),
    });
    if (!r.ok) throw new Error(r.status);
    badge("", `Gemini usage sent at ${new Date().toLocaleTimeString()}. Click to update now.`);
  } catch {
    badge("!", "The cooler-screen app is not answering on this PC.");
  }
}

chrome.runtime.onMessage.addListener((msg, sender) => {
  if (msg.type !== "usage" || sender.id !== chrome.runtime.id) return;
  if (sender.tab?.id === ourTab) closeOurs();
  send(msg);
});
chrome.action.onClicked.addListener(refresh);
chrome.alarms.onAlarm.addListener(refresh);
chrome.runtime.onInstalled.addListener(() => {
  chrome.alarms.create("refresh", { periodInMinutes: 15 });
  refresh();
});
chrome.runtime.onStartup.addListener(() => {
  chrome.alarms.create("refresh", { delayInMinutes: 1, periodInMinutes: 15 });
});
