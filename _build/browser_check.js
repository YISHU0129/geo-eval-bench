// 用系统 Chrome + CDP 补测三件之前没覆盖的事：
// 1) file:// 双击打开是否可用
// 2) 真 key 在浏览器里直连 DashScope（key 从 .env 读，不写进本文件、不打印）
// 3) 同一页面的稳定性（三次一致性）
const { spawn } = require("child_process");
const fs = require("fs");
const os = require("os");
const path = require("path");

const CHROME = process.argv[2] || "C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe";
const PORT = 9333;
const UDD = path.join(os.tmpdir(), "cdp-" + Date.now());
const PAGE = require("url").pathToFileURL(path.join(__dirname, "..", "index.html")).href;  // 相对路径，原为作者本机绝对路径，已改

function readEnv(name) {
  const txt = fs.readFileSync(process.env.EVAL_ENV || path.join(__dirname, "..", ".env"), "utf8");  // .env 不进仓库，用 EVAL_ENV 指定
  for (const line of txt.split(/\r?\n/)) {
    const m = line.match(/^\s*([A-Z0-9_]+)\s*=\s*(.*)$/);
    if (m && m[1] === name) return m[2].trim().replace(/^["']|["']$/g, "");
  }
  return "";
}
const KEY = readEnv("DASHSCOPE_API_KEY");
const BASE = readEnv("DASHSCOPE_BASE") || "https://dashscope.aliyuncs.com/compatible-mode/v1";

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

async function waitJSON(url, tries = 60) {
  for (let i = 0; i < tries; i++) {
    try {
      const r = await fetch(url);
      if (r.ok) return await r.json();
    } catch (e) {}
    await sleep(250);
  }
  throw new Error("devtools not ready");
}

(async () => {
  const out = { keyLoaded: !!KEY, keyLen: KEY.length, base: BASE, page: PAGE };
  const proc = spawn(CHROME, [
    "--headless=new",
    "--remote-debugging-port=" + PORT,
    "--user-data-dir=" + UDD,
    "--no-first-run",
    "--no-default-browser-check",
    "--disable-gpu",
    PAGE,
  ], { stdio: "ignore" });

  let ws;
  try {
    const ver = await waitJSON("http://127.0.0.1:" + PORT + "/json/version");
    out.chrome = ver.Browser;

    let target = null;
    for (let i = 0; i < 40 && !target; i++) {
      const list = await (await fetch("http://127.0.0.1:" + PORT + "/json")).json();
      target = list.find((t) => t.type === "page" && t.url.startsWith("file:"));
      if (!target) await sleep(250);
    }
    if (!target) throw new Error("no file:// target");
    out.targetUrl = target.url.slice(0, 80);

    ws = new WebSocket(target.webSocketDebuggerUrl);
    await new Promise((res, rej) => { ws.onopen = res; ws.onerror = rej; });

    let id = 0;
    const pending = new Map();
    ws.onmessage = (e) => {
      const m = JSON.parse(e.data);
      if (m.id && pending.has(m.id)) { pending.get(m.id)(m); pending.delete(m.id); }
    };
    const send = (method, params) =>
      new Promise((res) => { const i = ++id; pending.set(i, res); ws.send(JSON.stringify({ id: i, method, params })); });

    async function ev(expr) {
      const r = await send("Runtime.evaluate", { expression: expr, returnByValue: true, awaitPromise: true });
      if (r.result && r.result.exceptionDetails) {
        return { __err: JSON.stringify(r.result.exceptionDetails).slice(0, 300) };
      }
      return r.result && r.result.result ? r.result.result.value : undefined;
    }

    // 等页面脚本跑完
    for (let i = 0; i < 40; i++) {
      const ok = await ev("!!(window.__SELFTEST && window.EVAL_DATA)");
      if (ok === true) break;
      await sleep(250);
    }

    // 1) file:// 基本可用性
    out.fileProtocol = await ev(`(() => {
      const st = window.__SELFTEST || {};
      return {
        title: document.title,
        dataRows: window.EVAL_DATA ? window.EVAL_DATA.rows.length : null,
        selftest: { pass: !!(st.pass_overall && st.pass_counts && st.pass_consistency), acc: st.overall_at_1x },
        accShown: document.getElementById('kpi-acc').textContent,
        localStoreWritable: (() => { try { localStorage.setItem('__t','1'); const v = localStorage.getItem('__t') === '1'; localStorage.removeItem('__t'); return v; } catch(e) { return 'ERR:' + e.message; } })(),
        errPanel: document.getElementById('err').style.display
      };
    })()`);

    // 2) 五个 tab 能不能切
    out.tabs = await ev(`(() => {
      const res = {};
      ['overview','tol','detail','batch','extract'].forEach(t => {
        document.querySelector('nav button[data-tab="'+t+'"]').click();
        res[t] = document.getElementById('tab-'+t).classList.contains('on');
      });
      return res;
    })()`);

    // 3) 真 key 直连：单条 AI 抽取（file:// 的 null origin，最严的情况）
    if (KEY) {
      await ev(`(() => {
        document.querySelector('nav button[data-tab="extract"]').click();
        const p = document.getElementById('x-provider');
        p.value = 'dashscope'; p.dispatchEvent(new Event('change', {bubbles:true}));
        document.getElementById('x-base').value = ${JSON.stringify(BASE)};
        document.getElementById('x-model').value = 'qwen-plus';
        const k = document.getElementById('x-key');
        k.value = ${JSON.stringify(KEY)}; k.dispatchEvent(new Event('input', {bubbles:true}));
        document.getElementById('x-q').value = 'Q3';
        document.getElementById('btn-sample').click();
        document.getElementById('btn-ai').click();
      })()`);

      let txt = "";
      for (let i = 0; i < 80; i++) {
        txt = await ev("document.getElementById('x-out').innerText");
        if (txt && (txt.includes("正确") || txt.includes("错误") || txt.includes("部分正确") || txt.includes("没跑成"))) break;
        await sleep(500);
      }
      out.aiDirect = String(txt || "").replace(/\s+/g, " ").slice(0, 260);
    }

    // 4) 三次一致性（真 key，走同一页面）
    if (KEY) {
      await ev(`(() => {
        document.getElementById('x-q').value = 'Q3';
        document.getElementById('btn-sample').click();
        document.getElementById('btn-consist').click();
      })()`);
      let t2 = "";
      for (let i = 0; i < 120; i++) {
        t2 = await ev("document.getElementById('x-out').innerText");
        if (t2 && (t2.includes("三次抽取") || t2.includes("失败"))) break;
        await sleep(500);
      }
      out.aiConsist = String(t2 || "").replace(/\s+/g, " ").slice(0, 200);
    }

    out.consoleErrors = await ev(`(window.__errCount || 0)`);
    out.finalErrPanel = await ev("document.getElementById('err').style.display");
  } catch (e) {
    out.fatal = e.message;
  } finally {
    try { ws && ws.close(); } catch (e) {}
    try { proc.kill(); } catch (e) {}
    await sleep(500);
    try { fs.rmSync(UDD, { recursive: true, force: true }); } catch (e) {}
  }
  console.log(JSON.stringify(out, null, 1));
})();
