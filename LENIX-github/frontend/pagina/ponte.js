// Ponte da LENIX como página do Claude.
// Carrega o Python (Pyodide) no navegador, roda o servidor da LENIX dentro dele e entrega a ele as chamadas /api da interface.
// Guarda o banco no IndexedDB deste navegador e atende os pedidos de IA com o Claude da página.
(() => {
  const PYO = new URL("./py/", location.href).href;      // Python embutido na própria página: a página do Claude não deixa baixar de outros sites
  const PKGS = ["fastapi", "starlette", "pydantic", "sqlalchemy", "httpx", "ssl", "cryptography", "pillow", "fonttools", "tzdata", "sqlite3", "anyio"];
  const realFetch = window.fetch.bind(window);
  let pyFetch = realFetch;                                   // troca para o leitor de .txt em base64 durante a carga do Python
  const enc = new TextEncoder(), dec = new TextDecoder();
  let py, mod, bootErr = "", sampleOff = 0, last = { ia: "" };

  // ---------- tela de carregamento ----------
  const box = document.createElement("div");
  box.id = "ponte";
  box.innerHTML = '<style>#ponte{position:fixed;inset:auto 16px 16px auto;z-index:99;max-width:min(380px,calc(100vw - 32px));background:#0b1838;color:#eaf2ff;border:1px solid #2d4a8f;border-radius:6px;padding:12px 16px;font:14px/1.45 system-ui,sans-serif;box-shadow:0 10px 40px #0008}#ponte b{display:block;margin-bottom:2px}#ponte i{display:block;height:4px;background:#1b2e5c;border-radius:2px;margin-top:8px;overflow:hidden}#ponte i>span{display:block;height:100%;width:0;background:#2d7dff;transition:width .4s}#ponte.ok{display:none}#ponte.erro{border-color:#ff7a7a}#ponte button{margin-top:8px;font:inherit;color:#fff;background:#1f68e6;border:0;border-radius:4px;padding:6px 12px;cursor:pointer}</style><b></b><span></span><i><span></span></i>';
  const show = (t, s, p) => { box.querySelector("b").textContent = t; box.querySelector("span").textContent = s || ""; box.querySelector("i>span").style.width = (p || 0) + "%"; };
  addEventListener("DOMContentLoaded", () => document.body.append(box));
  show("Preparando a LENIX", "Na primeira vez, o navegador carrega o Python (cerca de 22 MB). Depois fica em cache.", 3);

  // ---------- banco guardado no navegador ----------
  const idb = () => new Promise((ok, no) => { try { const r = indexedDB.open("lenix", 1); r.onupgradeneeded = () => r.result.createObjectStore("k"); r.onsuccess = () => ok(r.result); r.onerror = () => no(r.error); } catch (e) { no(e); } });
  const kv = async (op, key, val) => { try { const db = await idb(); return await new Promise((ok, no) => { const t = db.transaction("k", op === "get" ? "readonly" : "readwrite").objectStore("k"); const r = op === "get" ? t.get(key) : t.put(val, key); r.onsuccess = () => ok(r.result); r.onerror = () => no(r.error); }); } catch { return undefined; } };
  let saveT = 0, saving = Promise.resolve();
  const save = (now) => { clearTimeout(saveT); const go = () => (saving = saving.then(async () => { try { await kv("put", "banco", py.FS.readFile("/data/lenix.db")); } catch {} })); if (now) return go(); saveT = setTimeout(go, 900); return saving; };

  // ---------- uma coisa por vez dentro do Python ----------
  let lock = Promise.resolve();
  const excl = (f) => { const r = lock.then(f, f); lock = r.catch(() => {}); return r; };

  // ---------- inicialização ----------
  // Cada etapa tem prazo: travar em silêncio vira mensagem clara, com o motivo técnico.
  const t0 = Date.now(); let stage = "";
  const step = (name, pct, p, secs) => { stage = name; show("Preparando a LENIX", name, pct); const tick = setInterval(() => show("Preparando a LENIX", `${name} (${Math.round((Date.now() - t0) / 1000)} s)`, pct), 1000);
    return Promise.race([p, new Promise((_, no) => setTimeout(() => no(new Error(`A etapa "${name}" passou de ${secs} s sem terminar.`)), secs * 1000))]).finally(() => clearInterval(tick)); };
  const ready = (async () => {
    try {
      // O servidor de páginas do Claude não entrega .whl nem .zip: esses arquivos vão em base64 (.txt) e são decodificados aqui.
      const rede = realFetch;
      pyFetch = async (u, o) => {
        const url = u instanceof Request ? u.url : String(u);
        if (url.startsWith(PYO) && /\.(whl|zip)$/.test(url)) {
          const r = await rede(url + ".txt");
          if (!r.ok) throw new Error("Arquivo do Python ausente: " + url.slice(PYO.length));
          const b = atob((await r.text()).trim()), a = new Uint8Array(b.length);
          for (let i = 0; i < b.length; i++) a[i] = b.charCodeAt(i);
          return new Response(a, { status: 200, headers: { "content-type": "application/octet-stream" } });
        }
        return rede(u, o);
      };
      await step("Baixando o Python", 10, new Promise((ok, no) => { const s = document.createElement("script"); s.src = PYO + "pyodide.js"; s.onload = ok; s.onerror = () => no(new Error("Não foi possível baixar o Python. Verifique a internet e recarregue a página.")); document.head.append(s); }), 90);
      py = await step("Iniciando o Python no navegador", 15, loadPyodide({ indexURL: PYO }), 240);
      await step("Carregando as bibliotecas do servidor", 35, py.loadPackage(PKGS, { messageCallback: () => {} }), 300);
      stage = "Instalando a empresa"; show("Preparando a LENIX", stage, 75);
      const files = await (await realFetch("./py.json")).json();
      for (const [p, c] of Object.entries(files)) { const full = "/lenix/" + p; py.FS.mkdirTree(full.slice(0, full.lastIndexOf("/"))); py.FS.writeFile(full, c.b64 ? Uint8Array.from(atob(c.b64), x => x.charCodeAt(0)) : c); }
      py.FS.mkdirTree("/data");
      const db = await kv("get", "banco"); if (db) py.FS.writeFile("/data/lenix.db", db);
      let secret = await kv("get", "segredo"); if (!secret) { secret = Array.from(crypto.getRandomValues(new Uint8Array(32)), b => b.toString(16).padStart(2, "0")).join(""); await kv("put", "segredo", secret); }
      py.globals.set("SEGREDO", secret); py.globals.set("FUSO", Intl.DateTimeFormat().resolvedOptions().timeZone || "America/Sao_Paulo");
      await py.runPythonAsync(`
import os, sys
os.environ.update(LENIX_ARTIFACT="1", LENIX_WORKER="0", LENIX_DATA_DIR="/data", LENIX_SECRET=SEGREDO, LENIX_TZ=FUSO, LENIX_STORAGE_QUOTA_MB="150")
sys.path.insert(0, "/lenix")
from app import browser
browser.start()`);
      mod = py.pyimport("app.browser");
      await save(true);
      show("LENIX pronta", "", 100); box.classList.add("ok");
      setTimeout(loop, 1500);
    } catch (e) {
      bootErr = `Etapa: ${stage}. ${String(e && e.message || e).slice(-500)}`; box.classList.add("erro"); console.error("LENIX boot:", e);
      show("A LENIX não abriu neste navegador", bootErr, 0); const b = document.createElement("button"); b.textContent = "Tentar de novo"; b.onclick = () => location.reload(); const c = document.createElement("button"); c.textContent = "Copiar o erro"; c.style.marginLeft = "8px"; c.onclick = () => navigator.clipboard.writeText(bootErr).catch(() => {}); box.append(b, c);
      throw e;
    }
  })();

  // ---------- Claude como cérebro da equipe ----------
  let sampleP;
  const getSample = () => (sampleP ||= (window.claude && window.claude.use ? window.claude.use("sample") : Promise.resolve(null)));
  async function serveAI() {
    const list = JSON.parse(await excl(() => mod.pending()));
    if (!list.length) return 0;
    const sample = Date.now() < sampleOff ? null : await getSample();
    for (const p of list) {
      let text = "", err = "";
      if (!sample) err = last.ia || "O Claude não está disponível nesta visualização da página. Abra a LENIX pelo seu próprio Claude.";
      else {
        const msgs = p.messages.map((m, i) => ({ role: m.role, content: i === 0 ? `INSTRUÇÕES DO SISTEMA\n${p.system}\n\n---\n\n${m.content}` : m.content }));
        try { text = (await sample(msgs, { modelTier: "default" })).text || ""; if (!text) err = "O Claude devolveu uma resposta vazia."; last.ia = ""; }
        catch (e) { err = (e && e.message) || "O Claude não respondeu."; if (e && (e.code === "rate_limited" || e.code === "not_granted")) { sampleOff = Date.now() + (e.code === "rate_limited" ? 120000 : 600000); last.ia = e.code === "not_granted" ? "Você não autorizou a página a usar o Claude. Recarregue e permita para a equipe trabalhar." : "Limite de uso do Claude atingido. A equipe retoma em alguns minutos."; err = last.ia; } }
      }
      await excl(() => mod.answer(p.key, text, err)); save();
    }
    return list.length;
  }

  // ---------- fila de trabalho da empresa ----------
  async function loop() {
    let n = 0;
    try { n = await excl(() => mod.work(4)); if (n) save(); n += await serveAI(); }
    catch (e) { console.error("LENIX:", e); }
    setTimeout(loop, n ? 400 : document.hidden ? 30000 : 5000);
  }

  // ---------- chamadas /api feitas pela interface ----------
  const jar = (() => { try { return JSON.parse(localStorage.getItem("lenix:cookies") || "{}"); } catch { return {}; } })();
  const keepJar = () => { try { localStorage.setItem("lenix:cookies", JSON.stringify(jar)); } catch {} };
  const b64 = (u8) => { let s = ""; for (let i = 0; i < u8.length; i += 32768) s += String.fromCharCode.apply(null, u8.subarray(i, i + 32768)); return btoa(s); };
  async function call(url, init) {
    await ready;
    const req = new Request(new URL(url, location.href), init), u = new URL(req.url), method = req.method;
    const headers = {}; req.headers.forEach((v, k) => (headers[k] = v));
    const body = ["GET", "HEAD"].includes(method) ? new Uint8Array() : new Uint8Array(await req.arrayBuffer());
    if (body.length) headers["content-length"] = String(body.length);
    for (let round = 0; round < 6; round++) {
      const c = Object.entries(jar).map(([k, v]) => `${k}=${v}`).join("; "); if (c) headers.cookie = c;
      const r = JSON.parse(await excl(() => mod.request(method, u.pathname + u.search, JSON.stringify(headers), b64(body))));
      const h = new Headers(); let ia = false;
      for (const [k, v] of r.headers) {
        if (k.toLowerCase() === "set-cookie") { const [nv] = v.split(";"), i = nv.indexOf("="), name = nv.slice(0, i), val = nv.slice(i + 1); if (/max-age=0|expires=thu, 01 jan 1970/i.test(v) || !val.replace(/"/g, "")) delete jar[name]; else jar[name] = val; keepJar(); }
        else h.append(k, v);
        if (k.toLowerCase() === "x-lenix-ia") ia = true;
      }
      if (r.status === 409 && ia) { if (!(await serveAI())) await new Promise(ok => setTimeout(ok, 1500)); continue; }      // a resposta da IA chegou: repete a chamada
      if (method !== "GET") save(u.pathname.endsWith("/restore"));
      const bytes = Uint8Array.from(atob(r.body), x => x.charCodeAt(0));
      return new Response([101, 204, 205, 304].includes(r.status) ? null : bytes, { status: r.status, headers: h });
    }
    return new Response(JSON.stringify({ detail: last.ia || "O Claude não respondeu a tempo. Tente de novo." }), { status: 503, headers: { "content-type": "application/json" } });
  }
  const local = (url) => { try { const u = new URL(url instanceof Request ? url.url : url, location.href); return u.origin === location.origin && u.pathname.startsWith("/api/") ? u : null; } catch { return null; } };
  window.fetch = (input, init) => local(input) ? call(input instanceof Request ? input.url : input, input instanceof Request ? Object.assign({ method: input.method, headers: input.headers, body: input.body, duplex: "half" }, init) : init) : pyFetch(input, init);

  // ---------- imagens, vídeos e downloads do servidor ----------
  const blobs = new Map();
  async function blobOf(path) { if (!blobs.has(path)) blobs.set(path, call(path).then(async r => { if (!r.ok) throw new Error(((await r.json().catch(() => ({}))).detail) || "Arquivo indisponível."); return { url: URL.createObjectURL(await r.blob()), name: decodeURIComponent((r.headers.get("content-disposition") || "").split("''")[1] || "") || path.split("/").pop(), type: r.headers.get("content-type") }; })); return blobs.get(path); }
  const fix = (el) => { for (const a of ["src", "poster"]) { const v = el.getAttribute && el.getAttribute(a); const u = v && local(v); if (u && !el.dataset.lenix) { el.dataset.lenix = "1"; el.removeAttribute(a); blobOf(u.pathname + u.search).then(b => el.setAttribute(a, b.url)).catch(() => (el.alt = "Arquivo indisponível")); } } };
  new MutationObserver(ms => { for (const m of ms) { if (m.type === "attributes") { m.target.dataset && delete m.target.dataset.lenix; fix(m.target); } else m.addedNodes.forEach(n => { if (n.nodeType === 1) { fix(n); n.querySelectorAll && n.querySelectorAll("img,video,source").forEach(fix); } }); } }).observe(document.documentElement, { subtree: true, childList: true, attributes: true, attributeFilter: ["src"] });
  window.lenixDownload = async (path) => {
    try {
      const u = local(path); const r = await call(u.pathname + u.search); if (!r.ok) throw new Error(((await r.json().catch(() => ({}))).detail) || "Arquivo indisponível.");
      const blob = await r.blob(), name = decodeURIComponent((r.headers.get("content-disposition") || "").split("''")[1] || (r.headers.get("content-disposition") || "").split('filename="')[1]?.replace('"', "") || "") || "lenix";
      const d = window.claude && window.claude.use ? await window.claude.use("downloads") : null;
      if (d) await d.save({ filename: name, data: blob });
      else { const t = blob.type.startsWith("image/") || blob.type.startsWith("video/") ? URL.createObjectURL(blob) : null; if (t) window.open(t); else throw new Error("O download não está disponível nesta visualização."); }
    } catch (e) { if (e && e.code !== "declined") window.dispatchEvent(new CustomEvent("lenix:aviso", { detail: (e && e.message) || "Não foi possível baixar." })); }
  };
  addEventListener("click", (e) => { const a = e.target.closest && e.target.closest("a[href]"); const u = a && local(a.getAttribute("href")); if (u) { e.preventDefault(); window.lenixDownload(u.pathname + u.search); } }, true);
  addEventListener("visibilitychange", () => { if (document.hidden && mod) save(true); });
})();
