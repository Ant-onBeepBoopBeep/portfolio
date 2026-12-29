const SERVER_URL = 'http://localhost:3000/api/message';

async function sendToServer(payload) {
  try {
    await fetch(SERVER_URL, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload)
    });
  } catch (error) {
    console.warn('Stream Overlay Clipboard: failed to reach local server', error);
  }
}

function getSelectedText(tabId) {
  return chrome.scripting.executeScript({
    target: { tabId },
    func: () => window.getSelection().toString().trim()
  }).then((results) => results?.[0]?.result || '');
}

async function handleSendText() {
  const [tab] = await chrome.tabs.query({ active: true, currentWindow: true });
  if (!tab?.id) {
    return;
  }
  const selectedText = await getSelectedText(tab.id);
  if (!selectedText) {
    return;
  }
  await sendToServer({ action: 'setText', text: selectedText });
}

async function handleClear() {
  await sendToServer({ action: 'clearText' });
}

chrome.commands.onCommand.addListener((command) => {
  if (command === 'send-text') {
    handleSendText();
  }
  if (command === 'clear-overlay') {
    handleClear();
  }
});
