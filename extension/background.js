// Follows one tab after its form was filled in, to notice the site's thank-you message. It reads no other tab.
async function watched(tabId) {
  const {watch} = await chrome.storage.session.get('watch');
  return watch && watch.tab === tabId && Date.now() < watch.until ? watch : null;
}

chrome.tabs.onUpdated.addListener(async (tabId, change) => {
  if (change.status !== 'complete' || !await watched(tabId)) return;
  // The browser refuses this when the tab moved to another site. Then the website asks the user instead.
  await chrome.scripting.executeScript({target: {tabId}, files: ['confirm.js', 'watch.js']}).catch(() => {});
});

chrome.runtime.onMessage.addListener(async (message, sender) => {
  const watch = message.confirmed && sender.tab && await watched(sender.tab.id);
  if (!watch) return;
  await chrome.storage.session.remove('watch');
  const {code, address} = await chrome.storage.local.get(['code', 'address']);
  try {
    const answer = await fetch(`${address}/extension/confirmed`, {method: 'POST',
      headers: {'Content-Type': 'application/json', 'X-AutoApply-Code': code || ''},
      body: JSON.stringify({application: watch.application, url: message.url, words: message.confirmed})});
    if ((await answer.json()).sent) {
      chrome.action.setBadgeBackgroundColor({color: '#ffab91', tabId: sender.tab.id});
      chrome.action.setBadgeText({text: '✓', tabId: sender.tab.id});
    }
  } catch (error) {
    // The website is closed. It asks about this application the next time it is opened.
  }
});
