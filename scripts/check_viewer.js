// Verify that viewer.html actually loads its model from file:// (no server, no windows).
// Usage: node check_viewer.js "C:/path/to/viewer.html" [--screenshot out.png]
const { spawn } = require('child_process');
const fs = require('fs');
const net = require('net');
const path = require('path');

const target = process.argv[2];
if (!target) { console.error('usage: node check_viewer.js <viewer.html> [--screenshot out.png]'); process.exit(2); }
const shotIdx = process.argv.indexOf('--screenshot');
const shotPath = shotIdx > 0 ? process.argv[shotIdx + 1] : null;

const CHROME_CANDIDATES = [
  'C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe',
  'C:\\Program Files (x86)\\Google\\Chrome\\Application\\chrome.exe',
  'C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe',
  'C:\\Program Files\\Microsoft\\Edge\\Application\\msedge.exe',
  'C:\\Program Files\\BraveSoftware\\Brave-Browser\\Application\\brave.exe',
  'C:\\Program Files\\Vivaldi\\Application\\vivaldi.exe',
  '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome',
  '/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge',
  '/Applications/Brave Browser.app/Contents/MacOS/Brave Browser',
  'google-chrome', 'chromium', 'microsoft-edge', 'brave-browser', 'vivaldi',
];

function findChrome() {
  for (const c of CHROME_CANDIDATES) {
    if (c.includes('/') || c.includes('\\')) { if (fs.existsSync(c)) return c; }
    else {
      const dirs = (process.env.PATH || '').split(path.delimiter);
      for (const d of dirs) { const p = path.join(d, c); if (fs.existsSync(p)) return p; }
    }
  }
  return null;
}

const chrome = findChrome();
if (!chrome) { console.error('no Chromium-based browser found'); process.exit(2); }

const fileUrl = 'file:///' + path.resolve(target).replace(/\\/g, '/');
const profile = path.join(require('os').tmpdir(), 'viewercheck_' + Date.now());
const sleep = (ms) => new Promise(r => setTimeout(r, ms));
// A fixed port collides with a second inspection or with another DevTools client.
const freePort = () => new Promise((resolve, reject) => {
  const srv = net.createServer();
  srv.unref();
  srv.on('error', reject);
  srv.listen(0, '127.0.0.1', () => {
    const { port } = srv.address();
    srv.close(() => resolve(port));
  });
});

(async () => {
  const port = await freePort();
  const proc = spawn(chrome, ['--headless=new', '--disable-gpu-sandbox', '--enable-unsafe-swiftshader',
    '--remote-debugging-port=' + port, '--user-data-dir=' + profile, '--no-first-run',
    '--no-default-browser-check', '--window-size=1200,900', fileUrl], { stdio: 'ignore' });

  let targetInfo = null;
  for (let i = 0; i < 30 && !targetInfo; i++) {
    await sleep(1000);
    try {
      const list = await (await fetch(`http://127.0.0.1:${port}/json/list`)).json();
      targetInfo = list.find(t => t.type === 'page');
    } catch (e) {}
  }
  if (!targetInfo) { console.log('STATUS: no target'); proc.kill(); process.exit(1); }

  const ws = new WebSocket(targetInfo.webSocketDebuggerUrl);
  let id = 0; const pending = new Map();
  const send = (method, params = {}) => new Promise(res => {
    const mid = ++id; pending.set(mid, res);
    ws.send(JSON.stringify({ id: mid, method, params }));
  });
  ws.onmessage = (ev) => {
    const m = JSON.parse(ev.data);
    if (m.id && pending.has(m.id)) { pending.get(m.id)(m.result); pending.delete(m.id); }
  };
  await new Promise(r => { ws.onopen = r; });

  const text = async () => {
    const r = await send('Runtime.evaluate', {
      expression: "document.getElementById('status')?.textContent || ''", returnByValue: true });
    return r?.result?.value || '';
  };

  let status = '';
  for (let i = 0; i < 90; i++) {
    status = await text();
    if (/^(Ready|Error)/i.test(status) || /error/i.test(status)) break;
    await sleep(1000);
  }
  console.log('STATUS:', status || '(empty)');

  if (shotPath) {
    const shot = await send('Page.captureScreenshot', { format: 'png' });
    if (shot?.data) { fs.writeFileSync(shotPath, Buffer.from(shot.data, 'base64')); console.log('screenshot:', shotPath); }
  }

  ws.close(); proc.kill();
  try { fs.rmSync(profile, { recursive: true, force: true }); } catch (e) {}
  process.exit(/^Ready/i.test(status) ? 0 : 1);
})();
