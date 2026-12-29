// Runs only in the tab whose form was just filled in, and only until the site confirms it. It sends one short message.
(() => {
  if (window.autoapplyWatching) return;
  window.autoapplyWatching = true;
  const end = Date.now() + 60 * 60 * 1000;
  const stop = () => { clearInterval(look); window.autoapplyWatching = false; };
  const look = setInterval(() => {
    if (Date.now() > end) return stop();
    const words = autoapplyConfirmed();
    if (!words) return;
    stop();
    chrome.runtime.sendMessage({confirmed: words, url: location.href}).catch(() => {});
  }, 1000);
})();
