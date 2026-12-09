// Records the demo: the real app (dev server :5173 + pipeline server :8000) on the room drawing,
// in a headless Chrome of its own (fresh profile), via the DevTools protocol. Frames only; encode.swift makes the mp4.
//   node Bo/pitch/demo/record.mjs <out_dir>
import { spawn } from "node:child_process";
import { mkdirSync, writeFileSync, rmSync } from "node:fs";
import { join, resolve } from "node:path";

const OUT = resolve(process.argv[2] ?? "frames");
const APP = "http://localhost:5173";
const PHOTO = resolve(new URL("../../app/public/samples/room/drawing.jpg", import.meta.url).pathname);
const W = 1920, H = 1080, PORT = 9333;
rmSync(OUT, { recursive: true, force: true });
mkdirSync(OUT, { recursive: true });
const profile = join(OUT, "..", "chrome-profile");
rmSync(profile, { recursive: true, force: true });

const chrome = spawn("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome", [
  "--headless=new", `--remote-debugging-port=${PORT}`, `--user-data-dir=${profile}`, `--window-size=${W},${H}`,
  "--use-angle=swiftshader", "--enable-unsafe-swiftshader", "--hide-scrollbars", "--force-device-scale-factor=1", "about:blank",
], { stdio: "ignore" });
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

let ws;
for (let i = 0; i < 50 && !ws; i++) {
  try {
    const list = await (await fetch(`http://127.0.0.1:${PORT}/json/list`)).json();
    const page = list.find((t) => t.type === "page");
    if (page) ws = new WebSocket(page.webSocketDebuggerUrl);
  } catch { await sleep(200); }
}
await new Promise((r) => ws.addEventListener("open", r));
let id = 0;
const pending = new Map();
const send = (method, params = {}) => new Promise((res, rej) => {
  const n = ++id;
  pending.set(n, { res, rej });
  ws.send(JSON.stringify({ id: n, method, params }));
});

// frames: kept only while recording; segments are joined end to end
let recording = false, segStart = 0, segOffset = 0, lastT = 0, count = 0;
const times = [];
ws.addEventListener("message", (ev) => {
  const m = JSON.parse(ev.data);
  if (m.id && pending.has(m.id)) {
    const { res, rej } = pending.get(m.id);
    pending.delete(m.id);
    m.error ? rej(new Error(m.error.message)) : res(m.result);
    return;
  }
  if (m.method === "Page.screencastFrame") {
    const { data, metadata, sessionId } = m.params;
    send("Page.screencastFrameAck", { sessionId });
    if (!recording) return;
    if (segStart === 0) segStart = metadata.timestamp;
    const t = segOffset + (metadata.timestamp - segStart);
    if (t <= lastT && count > 0) return;
    lastT = t;
    count++;
    writeFileSync(join(OUT, `${String(count).padStart(5, "0")}.jpg`), Buffer.from(data, "base64"));
    times.push(t.toFixed(4));
  }
});
const start = () => { recording = true; segStart = 0; };
const stop = () => { recording = false; segOffset = lastT + 0.04; };
const rec = async (ms) => { start(); await sleep(ms); stop(); };

const evalJs = async (expression) => (await send("Runtime.evaluate", { expression, awaitPromise: true, returnByValue: true })).result.value;
const waitFor = async (expr, ms = 30000) => {
  const t0 = Date.now();
  while (Date.now() - t0 < ms) { if (await evalJs(expr)) return true; await sleep(250); }
  throw new Error(`timed out: ${expr}`);
};
const goto = async (url) => { await send("Page.navigate", { url }); await sleep(1500); };
const clickText = (sel, text) => evalJs(`(() => { const b=[...document.querySelectorAll(${JSON.stringify(sel)})].find(e=>e.textContent.trim().startsWith(${JSON.stringify(text)})); if(!b) return false; b.click(); return true; })()`);
const setRange = (label, v) => evalJs(`(() => { const i=document.querySelector('input[aria-label="${label}"]'); if(!i) return false; Object.getOwnPropertyDescriptor(HTMLInputElement.prototype,'value').set.call(i,'${v}'); i.dispatchEvent(new Event('input',{bubbles:true})); return true; })()`);
const glide = async (toExpr, ms) => evalJs(`new Promise(r => { const y0=scrollY, y1=${toExpr}, t0=performance.now(); const f=t=>{const k=Math.min(1,(t-t0)/${ms}); const e=k<.5?2*k*k:1-Math.pow(-2*k+2,2)/2; scrollTo(0,y0+(y1-y0)*e); k<1?requestAnimationFrame(f):r(true)}; requestAnimationFrame(f) })`);

await send("Page.enable");
await send("Runtime.enable");
await send("DOM.enable");
await send("Emulation.setDeviceMetricsOverride", { width: W, height: H, deviceScaleFactor: 1, mobile: false });
await send("Page.startScreencast", { format: "jpeg", quality: 82, maxWidth: W, maxHeight: H, everyNthFrame: 1 });

// log in as Bo (demo log-in)
await goto(`${APP}/login`);
await waitFor(`!!document.querySelector('button')`);
await clickText("button", "Bo");
await waitFor(`location.pathname.startsWith('/dashboard')`);

// 1. upload the photo
await goto(`${APP}/new`);
await waitFor(`!!document.querySelector('input[type=file]')`);
// the room photo from the app's own samples, handed to the file input as a user's pick would be
await evalJs(`(async () => { const b = await (await fetch('/samples/room/drawing.jpg')).blob(); const dt = new DataTransfer(); dt.items.add(new File([b], 'room.jpg', { type: 'image/jpeg' })); const i = document.querySelector('input[type=file]'); i.files = dt.files; i.dispatchEvent(new Event('change', { bubbles: true })); return true })()`);
await evalJs(`(() => { const i=document.querySelector('input.input'); Object.getOwnPropertyDescriptor(HTMLInputElement.prototype,'value').set.call(i,'The room'); i.dispatchEvent(new Event('input',{bubbles:true})); return true })()`);
await sleep(800);
start();
await sleep(3500);
await clickText("button", "Analyse the drawing");
await sleep(4500);
stop();
await waitFor(`location.pathname.endsWith('/hand')`, 180000);
await sleep(3500);

// 2. hand simulation
start();
await sleep(2500);
await setRange("Playback speed", 0.97);
await evalJs(`(document.querySelector('button.play[aria-label="Play"]')?.click(), true)`);
await sleep(15000);
stop();

// 3. robot simulation
await evalJs(`(document.querySelector('a[href$="/robot"]')?.click(), true)`);
await waitFor(`location.pathname.endsWith('/robot')`);
await sleep(4000);
start();
await sleep(2000);
await setRange("Playback speed", 1);
await evalJs(`(document.querySelector('button.play[aria-label="Play"]')?.click(), true)`);
await sleep(17000);
stop();

// 4. compare and export
await evalJs(`(document.querySelector('a[href$="/export"]')?.click(), true)`);
await waitFor(`location.pathname.endsWith('/export')`);
await sleep(3000);
start();
await sleep(3000);
await glide(`document.querySelector('.compare')?.getBoundingClientRect().top + scrollY - 40`, 3500);
await sleep(6000);
await glide(`(() => { const c = document.querySelector('.compare').getBoundingClientRect(); return c.bottom + scrollY - innerHeight + 48; })()`, 2500);
await sleep(3000);
stop();

writeFileSync(join(OUT, "times.txt"), times.join("\n") + "\n");
console.log(`frames ${count}, length ${lastT.toFixed(1)} s`);
await send("Page.stopScreencast");
ws.close();
chrome.kill();
process.exit(0);
