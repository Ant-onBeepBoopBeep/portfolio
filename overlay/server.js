const http = require('http');
const fs = require('fs');
const path = require('path');
const WebSocket = require('ws');

const PORT = process.env.PORT || 3000;
const PUBLIC_DIR = __dirname;

const currentState = {
  text: '',
  visible: false,
  style: {
    color: '#ffffff',
    fontSize: '48px',
    textAlign: 'center',
    position: 'center',
    animation: 'fade',
    autoHideSec: 0
  }
};

function sendJson(res, data, status = 200) {
  const body = JSON.stringify(data);
  res.writeHead(status, {
    'Content-Type': 'application/json',
    'Access-Control-Allow-Origin': '*',
    'Access-Control-Allow-Headers': 'Content-Type'
  });
  res.end(body);
}

function broadcast(wss, data) {
  const payload = JSON.stringify(data);
  wss.clients.forEach((client) => {
    if (client.readyState === WebSocket.OPEN) {
      client.send(payload);
    }
  });
}

function handleApiMessage(wss, body) {
  let message;
  try {
    message = JSON.parse(body);
  } catch (error) {
    return { error: 'Invalid JSON' };
  }

  if (message.action === 'setText') {
    currentState.text = String(message.text || '').trim();
    currentState.visible = !!currentState.text;
    if (message.style && typeof message.style === 'object') {
      currentState.style = { ...currentState.style, ...message.style };
    }
    if (message.autoHideSec != null) {
      currentState.style.autoHideSec = Number(message.autoHideSec) || 0;
    }
    broadcast(wss, { type: 'update', state: currentState });
    return { ok: true };
  }

  if (message.action === 'clearText') {
    currentState.visible = false;
    broadcast(wss, { type: 'update', state: currentState });
    return { ok: true };
  }

  if (message.action === 'status') {
    return { ok: true, state: currentState };
  }

  return { error: 'Unknown action' };
}

const server = http.createServer((req, res) => {
  if (req.method === 'OPTIONS') {
    res.writeHead(204, {
      'Access-Control-Allow-Origin': '*',
      'Access-Control-Allow-Methods': 'GET,POST,OPTIONS',
      'Access-Control-Allow-Headers': 'Content-Type'
    });
    return res.end();
  }

  if (req.method === 'POST' && req.url === '/api/message') {
    let body = '';
    req.on('data', (chunk) => (body += chunk));
    req.on('end', () => {
      const result = handleApiMessage(wss, body);
      if (result.error) {
        sendJson(res, { error: result.error }, 400);
      } else {
        sendJson(res, result);
      }
    });
    return;
  }

  if (req.url === '/status') {
    sendJson(res, { ok: true, state: currentState });
    return;
  }

  const safePath = req.url === '/' ? '/widget.html' : req.url;
  const filePath = path.join(PUBLIC_DIR, safePath.split('?')[0]);
  if (!['/widget.html','/widget.js','/widget.css'].includes(safePath.split('?')[0])) {
    res.writeHead(403);
    return res.end('Forbidden');
  }

  fs.readFile(filePath, (err, data) => {
    if (err) {
      res.writeHead(404);
      return res.end('Not found');
    }
    const ext = path.extname(filePath).toLowerCase();
    const mimeTypes = {
      '.html': 'text/html; charset=utf-8',
      '.js': 'application/javascript; charset=utf-8',
      '.css': 'text/css; charset=utf-8',
      '.json': 'application/json; charset=utf-8'
    };
    res.writeHead(200, { 'Content-Type': mimeTypes[ext] || 'application/octet-stream' });
    res.end(data);
  });
});

const wss = new WebSocket.Server({ noServer: true });

wss.on('connection', (socket) => {
  socket.send(JSON.stringify({ type: 'update', state: currentState }));
  socket.on('message', (message) => {
    let payload;
    try {
      payload = JSON.parse(message);
    } catch (error) {
      return;
    }
    if (payload.action === 'status') {
      socket.send(JSON.stringify({ type: 'update', state: currentState }));
    }
  });
});

server.on('upgrade', (req, socket, head) => {
  if (req.url === '/ws') {
    wss.handleUpgrade(req, socket, head, (ws) => {
      wss.emit('connection', ws, req);
    });
  } else {
    socket.destroy();
  }
});

server.listen(PORT, '127.0.0.1', () => {
  console.log(`Stream Overlay Clipboard server running at http://localhost:${PORT}`);
  console.log('OBS Browser Source URL: http://localhost:' + PORT + '/');
});

