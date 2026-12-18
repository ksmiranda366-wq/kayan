"""Roda a LENIX como no navegador (modo página): sem threads, sem internet, IA atendida pela página.
Executado em processo separado por test_lenix.py::test_modo_pagina."""
import asyncio, base64, json, os, sys, tempfile, threading
os.environ.update(LENIX_ARTIFACT="1", LENIX_WORKER="0", LENIX_DATA_DIR=tempfile.mkdtemp(), LENIX_SECRET="t")
os.environ.pop("DATABASE_URL", None)
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
from app import browser
from tests import fake


def no_threads(*a, **k): raise AssertionError("o modo página não pode criar threads")
threading.Thread.start = no_threads
import shutil; _w = shutil.which; shutil.which = lambda n, *a, **k: None if n in ("ffmpeg", "ffprobe", "espeak-ng") else _w(n, *a, **k)      # o navegador não tem esses programas
browser.start()
jar = {}


def call(method, path, body=None, ctype="application/json", raw=None):
    h = {"x-lenix": "1", **({"cookie": "; ".join(f"{k}={v}" for k, v in jar.items())} if jar else {})}
    b = raw if raw is not None else json.dumps(body).encode() if body is not None else b""
    if b: h["content-type"] = ctype; h["content-length"] = str(len(b))
    for _ in range(6):            # 409 = a página precisa pedir ao Claude e repetir
        r = json.loads(asyncio.run(browser.request(method, path, json.dumps(h), base64.b64encode(b).decode())))
        for k, v in r["headers"]:
            if k.lower() == "set-cookie": n, _, rest = v.partition("="); val = rest.split(";")[0]; jar.pop(n, None) if "Max-Age=0" in v or not val.strip('"') else jar.__setitem__(n, val)
        if r["status"] == 409 and ("x-lenix-ia", "1") in [(k.lower(), v) for k, v in r["headers"]]: serve(); continue
        return r["status"], base64.b64decode(r["body"])


def serve():
    for p in json.loads(browser.pending()): browser.answer(p["key"], fake.llm(p["system"], p["messages"][-1]["content"]))


def ok(m, p, b=None, **k):
    s, body = call(m, p, b, **k); assert s == 200, (p, s, body[:300]); return json.loads(body) if body[:1] in (b"{", b"[") else body


ok("POST", "/api/setup", {"nome": "Kayan", "email": "ceo@lenix.com", "senha": "senha-forte-1"}); assert ok("GET", "/api/me")["role"] == "owner"
st = ok("GET", "/api/state"); assert st["ia"] and len(st["agentes"]) == 76
assert ok("GET", "/api/providers")["provedores"][0]["preset"] == "claude"
cid = ok("POST", "/api/r/clients", {"name": "Café Aurora", "segment": "cafeteria"})["id"]
r = ok("POST", "/api/command", {"texto": "Quero vender mais no inverno, Café Aurora"}); assert r["projeto"] and r["mensagem"]["source"] == "ia"
assert len([m for m in ok("GET", "/api/command") if m["user_id"]]) == 1          # a repetição não duplicou a ordem
for _ in range(80):            # laço da página: trabalha, atende a IA, retoma
    n = browser.work(); pend = json.loads(browser.pending()); serve()
    if not n and not pend: break
d = ok("GET", f"/api/projects/{r['projeto']['id']}"); st = {t["kind"]: t["status"] for t in d["lista"]}
assert st["pesquisa_mercado"] == "concluida" and st["roteiro"] == "concluida" and st["calendario"] == "concluida", st
assert "video" not in st and st["consolidacao"] == "aprovacao", st       # sem FFmpeg, a diretoria entrega o roteiro no lugar do vídeo
assert "modo página" in ok("GET", f"/api/tasks/{next(t['id'] for t in d['lista'] if t['kind'] == 'pesquisa_mercado')}")["params"]["ferramentas"][0]["erro"]
t = ok("POST", "/api/tasks", {"titulo": "Logo nova", "tipo": "marca", "cliente_id": cid})
for _ in range(20):
    browser.work(); serve()
assert ok("GET", f"/api/tasks/{t['id']}")["status"] == "concluida"
f = ok("GET", "/api/files"); png = next(x for x in f if x["mime"] == "image/png"); assert ok("GET", f"/api/file/{png['id']}")[:4] == b"\x89PNG"
bd = b"----x"; up = b"--" + bd + b'\r\nContent-Disposition: form-data; name="arquivo"; filename="a.png"\r\nContent-Type: image/png\r\n\r\n' + b"\x89PNG" + b"0" * 60 + b"\r\n--" + bd + b"--\r\n"
assert ok("POST", f"/api/files?client_id={cid}", raw=up, ctype="multipart/form-data; boundary=" + bd.decode())["size"] == 64
ok("POST", "/api/agents/5/talk", {"texto": "Como vai o trabalho?"})
ok("POST", "/api/meetings", {"tema": "Como aumentar a recompra?"})
for _ in range(60):
    n = browser.work(); p = json.loads(browser.pending()); serve()
    if not n and not p: break
assert ok("GET", "/api/meetings")[0]["status"] == "encerrada", ok("GET", "/api/meetings")[0]
s, _ = call("POST", "/api/command", {"texto": "x"}, ctype="application/json"); assert s == 200
raw = ok("GET", "/api/system/backup/full"); assert raw[:2] == b"\x1f\x8b"
ok("POST", "/api/logout"); assert call("GET", "/api/me")[0] == 401
print("modo página ok")
