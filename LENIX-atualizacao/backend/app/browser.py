"""Ponte para rodar a LENIX inteira dentro do navegador (Pyodide), sem servidor.
O JavaScript entrega requisições HTTP ao app ASGI, roda a fila e atende os pedidos de IA com o Claude da página."""
import asyncio, base64, json, os
from datetime import timedelta

# Sem threads no navegador: as rotas síncronas do FastAPI e do Starlette rodam direto.
import contextlib, sys
import starlette.concurrency as _sc
_orig = (_sc.run_in_threadpool, getattr(_sc, "contextmanager_in_threadpool", None))


async def _direct(fn, *a, **k): return fn(*a, **k)


@contextlib.asynccontextmanager
async def _cm_direct(cm):
    try: v = cm.__enter__()
    except Exception: raise
    try: yield v
    except BaseException as e:
        if not cm.__exit__(type(e), e, e.__traceback__): raise
    else: cm.__exit__(None, None, None)


def _patch():
    import anyio.to_thread
    async def run_sync(fn, *a, **k): return fn(*a)       # tudo que iria para outra thread roda aqui mesmo
    anyio.to_thread.run_sync = run_sync
    import fastapi.concurrency, fastapi.routing, fastapi.dependencies.utils, starlette.datastructures, starlette.routing, starlette.formparsers  # noqa: F401
    for m in list(sys.modules.values()):
        try:
            if getattr(m, "run_in_threadpool", None) is _orig[0]: m.run_in_threadpool = _direct
            if _orig[1] and getattr(m, "contextmanager_in_threadpool", None) is _orig[1]: m.contextmanager_in_threadpool = _cm_direct
        except Exception: pass


# Sem internet no navegador: a página só fala com o Claude. Chamadas de rede falham na hora, com mensagem clara.
import httpx
class _NoNet(httpx.BaseTransport):
    def handle_request(self, request): raise httpx.ConnectError("Sem acesso à internet no modo página. Use a versão instalada para pesquisar na web e conectar redes.", request=request)
_C = httpx.Client.__init__
def _client(self, *a, **k): k["transport"] = _NoNet(); _C(self, *a, **k)
httpx.Client.__init__ = _client
for _n in ("get", "post", "request", "stream"):
    setattr(httpx, _n, (lambda n: lambda *a, **k: getattr(httpx.Client(), n)(*a, **k))(_n))

from . import config, engine, main, autonomy, providers
from .db import Session, now
from .models import AiCache, Provider

app = main.app
_patch()
_ready = False


def start():
    global _ready
    if not _ready:
        main.init()
        with Session() as db:
            if not db.query(Provider).filter_by(preset="claude").first():
                d = providers.PRESETS["claude"]; db.add(Provider(preset="claude", enabled=True, free_confirmed=True, priority=1, key_enc="", **{k: d[k] for k in ("name", "base_url", "model", "image_model", "rpm", "rpd")})); db.commit()
        _ready = True
    return True


async def request(method, path, headers_json, body_b64):
    """Uma requisição HTTP completa contra o app. Devolve JSON com status, cabeçalhos e corpo em base64."""
    hs = json.loads(headers_json); body = base64.b64decode(body_b64) if body_b64 else b""
    p, _, q = path.partition("?")
    scope = {"type": "http", "asgi": {"version": "3.0"}, "http_version": "1.1", "method": method, "scheme": "https", "path": p, "raw_path": p.encode(), "query_string": q.encode(), "root_path": "",
             "headers": [(k.lower().encode(), str(v).encode()) for k, v in hs.items()], "client": ("127.0.0.1", 1), "server": ("lenix.local", 443)}
    sent = False
    async def receive():
        nonlocal sent
        if sent: return {"type": "http.disconnect"}
        sent = True; return {"type": "http.request", "body": body, "more_body": False}
    out = {"status": 500, "headers": [], "body": b""}
    async def send(m):
        if m["type"] == "http.response.start": out["status"] = m["status"]; out["headers"] = [(k.decode(), v.decode()) for k, v in m["headers"]]
        elif m["type"] == "http.response.body": out["body"] += m.get("body", b"")
    await app(scope, receive, send)
    return json.dumps({"status": out["status"], "headers": out["headers"], "body": base64.b64encode(out["body"]).decode()})


def work(limit=6):
    """Um passo da fila: poucas tarefas por vez, para a página continuar respondendo."""
    n = engine.drain(limit)
    if not n: autonomy.cycle()
    return n


def pending():
    with Session() as db: return json.dumps([{"key": c.key, "system": c.system, "messages": c.messages, "json": c.want_json} for c in db.query(AiCache).filter_by(status="pendente").limit(4)])


def answer(key, text, error=""):
    with Session() as db:
        c = db.get(AiCache, key)
        if c: c.answer, c.error, c.status = text or "", error or "", "erro" if error else "pronta"
        db.commit(); engine.unblock(db, ("navegador",)); db.commit()
    return True
