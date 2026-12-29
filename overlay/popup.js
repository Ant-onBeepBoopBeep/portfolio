const SERVER_URL = 'http://localhost:3000/api/message';
const KEY_PRESETS = 'streamOverlayClipboard.presets';
const KEY_HISTORY = 'streamOverlayClipboard.history';

const manualText = document.getElementById('manualText');
const sendButton = document.getElementById('sendButton');
const clearButton = document.getElementById('clearButton');
const sendSelectedButton = document.getElementById('sendSelectedButton');
const presetsList = document.getElementById('presetsList');
const historyList = document.getElementById('historyList');
const addPreset = document.getElementById('addPreset');
const clearHistory = document.getElementById('clearHistory');
const autoHide = document.getElementById('autoHide');
const statusBar = document.getElementById('statusBar');

function loadStorage(key, fallback) {
  try {
    return JSON.parse(localStorage.getItem(key)) || fallback;
  } catch {
    return fallback;
  }
}

function saveStorage(key, value) {
  localStorage.setItem(key, JSON.stringify(value));
}

function renderList(listElement, items, clickHandler) {
  listElement.innerHTML = '';
  items.slice().reverse().forEach((item) => {
    const button = document.createElement('button');
    button.type = 'button';
    button.textContent = item;
    button.addEventListener('click', () => clickHandler(item));
    listElement.appendChild(button);
  });
}

function updateLists() {
  const presets = loadStorage(KEY_PRESETS, []);
  const history = loadStorage(KEY_HISTORY, []);
  renderList(presets, presets, (text) => {
    manualText.value = text;
    manualText.focus();
  });
  renderList(history, history, (text) => sendText(text));
}

async function fetchServer(payload) {
  try {
    const response = await fetch(SERVER_URL, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload)
    });
    return response.ok;
  } catch (error) {
    statusBar.textContent = 'Ошибка: не удалось подключиться к локальному серверу.';
    return false;
  }
}

function addToHistory(text) {
  if (!text.trim()) return;
  const history = loadStorage(KEY_HISTORY, []);
  const updated = [text.trim(), ...history.filter((item) => item !== text.trim())].slice(0, 20);
  saveStorage(KEY_HISTORY, updated);
  updateLists();
}

async function sendText(text) {
  const payload = {
    action: 'setText',
    text: text.trim(),
    autoHideSec: Number(autoHide.value) || 0
  };
  if (!payload.text) {
    statusBar.textContent = 'Введите текст перед отправкой.';
    return;
  }
  if (await fetchServer(payload)) {
    addToHistory(payload.text);
    statusBar.textContent = 'Текст отправлен на OBS.';
  }
}

async function clearOverlay() {
  if (await fetchServer({ action: 'clearText' })) {
    statusBar.textContent = 'Оверлей очищен.';
  }
}

async function sendSelectedText() {
  const [tab] = await chrome.tabs.query({ active: true, currentWindow: true });
  if (!tab?.id) {
    statusBar.textContent = 'Активная вкладка не найдена.';
    return;
  }

  try {
    const results = await chrome.scripting.executeScript({
      target: { tabId: tab.id },
      func: () => window.getSelection().toString().trim()
    });
    const selection = results?.[0]?.result || '';
    if (!selection) {
      statusBar.textContent = 'Текст не выделен.';
      return;
    }
    manualText.value = selection;
    await sendText(selection);
  } catch (error) {
    statusBar.textContent = 'Не удалось получить выделенный текст.';
  }
}

sendButton.addEventListener('click', () => sendText(manualText.value));
clearButton.addEventListener('click', clearOverlay);
sendSelectedButton.addEventListener('click', sendSelectedText);
addPreset.addEventListener('click', () => {
  const text = manualText.value.trim();
  if (!text) return;
  const presets = loadStorage(KEY_PRESETS, []);
  const updated = [text, ...presets.filter((item) => item !== text)].slice(0, 10);
  saveStorage(KEY_PRESETS, updated);
  updateLists();
  statusBar.textContent = 'Пресет сохранён.';
});
clearHistory.addEventListener('click', () => {
  saveStorage(KEY_HISTORY, []);
  updateLists();
  statusBar.textContent = 'История очищена.';
});

updateLists();
statusBar.textContent = 'Сервер: http://localhost:3000';
