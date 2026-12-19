// Open a page in headless Chromium and screenshot it once an element says it is ready.
// Shared by contact_sheet.py; usable on its own for any local page that sets
// <element id="status"> to "Ready" when it has finished drawing.
//
// Usage:
//   node page_shot.js <url> --screenshot out.png [--width 1520] [--height 1000]
//                          [--status-id status] [--timeout 240] [--browser path]
const { spawn } = require('child_process');
const fs = require('fs');
const net = require('net');
const os = require('os');
const path = require('path');

const url = process.argv[2];
if (!url || url.startsWith('--')) {
  console.error('usage: node page_shot.js <url> --screenshot out.png [--width N] [--height N]');
  process.exit(2);
}
const arg = (name, def) => {
  const i = process.argv.indexOf(name);
  return i > 0 && process.argv[i + 1] ? process.argv[i + 1] : def;
};

const shotPath = arg('--screenshot', null);
const WIDTH = parseInt(arg('--width', '1520'), 10);
const HEIGHT = parseInt(arg('--height', '1000'), 10);
const STATUS_ID = arg('--status-id', 'status');
const READY_RE = arg('--ready', '^(Ready|Error)');
const TIMEOUT = parseInt(arg('--timeout', '240'), 10) * 1000;

const CANDIDATES = [
  process.env.PAGE_SHOT_BROWSER,
  'C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe',
  'C:\\Program Files (x86)\\Google\\Chrome\\Application\\chrome.exe',
  path.join(process.env.LOCALAPPDATA || '', 'Google\\Chrome\\Application\\chrome.exe'),
  path.join(process.env.LOCALAPPDATA || '', 'Yandex\\YandexBrowser\\Application\\browser.exe'),
  'C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe',
  'C:\\Program Files\\Microsoft\\Edge\\Application\\msedge.exe',
  path.join(process.env.LOCALAPPDATA || '', 'BraveSoftware\\Brave-Browser\\Application\\brave.exe'),
  'C:\\Program Files\\Vivaldi\\Application\\vivaldi.exe',
  path.join(process.env.APPDATA || '', 'Opera Software\\Opera Stable\\opera.exe'),
  '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome',
  '/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge',
  'google-chrome', 'chromium', 'microsoft-edge', 'brave-browser',
];

function findChrome(explicit) {
  if (explicit && explicit !== 'auto') return explicit;
  for (const c of CANDIDATES) {
    if (!c) continue;
    if (c.includes('/') || c.includes('\\')) {
      if (fs.existsSync(c)) return c;
    } else {
      for (const d of (process.env.PATH || '').split(path.delimiter)) {
        const p = path.join(d, c);
        if (fs.existsSync(p)) return p;
      }
    }
  }
  return null;
}

const freePort = () => new Promise((resolve, reject) => {
  const srv = net.createServer();
  srv.unref();
  srv.on('error', reject);
  srv.listen(0, '127.0.0.1', () => {
    const { port } = srv.address();
    srv.close(() => resolve(port));
  });
});

const sleep = (ms) => new Promise(r => setTimeout(r, ms));

(async () => {
  const chrome = findChrome(arg('--browser', 'auto'));
  if (!chrome) {
    console.error('no Chromium-based browser found; pass --browser <path to chrome/edge>');
    process.exit(2);
  }
  console.log('browser:', chrome);

  const port = await freePort();
  const profile = path.join(os.tmpdir(), 'pageshot_' + Date.now());
  const proc = spawn(chrome, [
    '--headless=new', '--disable-gpu-sandbox', '--enable-unsafe-swiftshader',
    '--remote-debugging-port=' + port, '--user-data-dir=' + profile,
    '--no-first-run', '--no-default-browser-check', '--hide-scrollbars',
    '--window-size=' + WIDTH + ',' + HEIGHT, url,
  ], { stdio: 'ignore' });

  const cleanup = () => {
    try { proc.kill(); } catch (e) {}
    try { fs.rmSync(profile, { recursive: true, force: true }); } catch (e) {}
  };

  let target = null;
  for (let i = 0; i < 30 && !target; i++) {
    await sleep(500);
    try {
      const list = await (await fetch(`http://127.0.0.1:${port}/json/list`)).json();
      target = list.find(t => t.type === 'page');
    } catch (e) {}
  }
  if (!target) { console.error('STATUS: no target'); cleanup(); process.exit(1); }

  const ws = new WebSocket(target.webSocketDebuggerUrl);
  let id = 0;
  const pending = new Map();
  const send = (method, params = {}) => new Promise(res => {
    const mid = ++id;
    pending.set(mid, res);
    ws.send(JSON.stringify({ id: mid, method, params }));
  });
  ws.onmessage = (ev) => {
    const m = JSON.parse(ev.data);
    if (m.id && pending.has(m.id)) { pending.get(m.id)(m.result); pending.delete(m.id); }
  };
  await new Promise(r => { ws.onopen = r; });

  const readStatus = async () => {
    const r = await send('Runtime.evaluate', {
      expression: `document.getElementById(${JSON.stringify(STATUS_ID)})?.textContent || ''`,
      returnByValue: true,
    });
    return (r?.result?.value || '').trim();
  };

  const re = new RegExp(READY_RE);
  const started = Date.now();
  let status = '';
  let lastLogged = '';
  while (Date.now() - started < TIMEOUT) {
    status = await readStatus();
    if (re.test(status)) break;
    if (status && status !== lastLogged) { console.log('  ...', status); lastLogged = status; }
    await sleep(500);
  }
  console.log('STATUS:', status || '(empty)');

  let ok = re.test(status) && !/^Error/i.test(status);
  if (shotPath) {
    const shot = await send('Page.captureScreenshot', {
      format: 'png', captureBeyondViewport: true,
    });
    if (shot?.data) {
      fs.writeFileSync(shotPath, Buffer.from(shot.data, 'base64'));
      console.log('screenshot:', shotPath);
    } else {
      ok = false;
      console.error('screenshot failed');
    }
  }

  ws.close();
  cleanup();
  process.exit(ok ? 0 : 1);
})();
