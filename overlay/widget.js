const statusElement = document.getElementById('connectionStatus');
const overlay = document.getElementById('overlay');
const overlayText = document.getElementById('overlayText');
let hideTimer = null;

function updateOverlay(state) {
  overlayText.textContent = state.text || '';
  overlay.style.color = state.style.color || '#ffffff';
  overlayText.style.fontSize = state.style.fontSize || '48px';
  overlayText.style.textAlign = state.style.textAlign || 'center';

  overlay.classList.remove('top-left', 'top-right', 'bottom-left', 'bottom-right', 'center', 'fade', 'slide');
  overlay.classList.add(state.style.position || 'center');
  overlay.classList.add(state.style.animation === 'slide' ? 'slide' : 'fade');

  if (state.visible && state.text) {
    overlay.classList.add('visible');
    if (hideTimer) {
      clearTimeout(hideTimer);
    }
    if (state.style.autoHideSec > 0) {
      hideTimer = setTimeout(() => {
        overlay.classList.remove('visible');
      }, state.style.autoHideSec * 1000);
    }
  } else {
    overlay.classList.remove('visible');
  }
}

function connect() {
  const socket = new WebSocket(`ws://${location.host}/ws`);

  socket.addEventListener('open', () => {
    statusElement.textContent = 'Соединение установлено.';
  });

  socket.addEventListener('message', (event) => {
    let payload;
    try {
      payload = JSON.parse(event.data);
    } catch {
      return;
    }
    if (payload.type === 'update' && payload.state) {
      updateOverlay(payload.state);
    }
  });

  socket.addEventListener('close', () => {
    statusElement.textContent = 'Связь потеряна. Переподключение...';
    setTimeout(connect, 1200);
  });

  socket.addEventListener('error', () => {
    statusElement.textContent = 'Ошибка WebSocket. Переподключение...';
    socket.close();
  });
}

connect();
