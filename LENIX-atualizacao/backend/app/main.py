import logging, threading
from contextlib import asynccontextmanager
from urllib.parse import quote
from fastapi import Body, Depends, FastAPI, File as Up, HTTPException, Request, Response, UploadFile
from fastapi.middleware.gzip import GZipMiddleware
from starlette.datastructures import MutableHeaders
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel, Field
from sqlalchemy import text
from . import api, autonomy, providers, config, directorate, engine, memory, ops, org, social
from .db import Base, Session, engine as dbe, get_db, now, row
from .models import *
from .models import File as FileRow
from .security import COOKIE, DUMMY, check_password, client_ip, current_user, hash_password, is_https, limiter, log, open_session, owner, portal_user, th

logging.basicConfig(level="INFO", format="%(asctime)s %(levelname)s %(name)s %(message)s")


def migrate():
    """Versões novas só acrescentam: cria tabelas e colunas que faltam, sem tocar nos dados."""
    from sqlalchemy import inspect
    Base.metadata.create_all(dbe); ins = inspect(dbe)
    for t in Base.metadata.sorted_tables:
        have = {c["name"] for c in ins.get_columns(t.name)}
        for c in t.columns:
            if c.name not in have:
                with dbe.begin() as k: k.execute(text(f'ALTER TABLE {t.name} ADD COLUMN {c.name} {c.type.compile(dbe.dialect)}'))
                logging.getLogger("lenix").info("coluna %s.%s criada", t.name, c.name)


def init():
    migrate()
    with Session() as db:
        org.seed(db)
        # depois de uma queda, ninguém pode aparecer trabalhando sem estar
        db.query(Agent).filter(Agent.status != "livre").update({"status": "livre", "current_task_id": None})
        for t in db.query(Task).filter_by(status="executando"): t.status, t.lease_until = "fila", None
        db.query(Task).filter(Task.status.in_(("revisao", "auditoria"))).update({"lease_until": None}); db.commit()


@asynccontextmanager
async def life(app):
    init()
    if config.WORKER: threading.Thread(target=engine.worker, daemon=True, name="trabalhador").start()
    from . import despertador; despertador.start()
    yield

app = FastAPI(title="LENIX AI Marketing Corporation", version=config.VERSION, lifespan=life, docs_url=None, redoc_url=None, openapi_url=None)
app.add_middleware(GZipMiddleware, minimum_size=1200, compresslevel=5)


CSP = "default-src 'self'; img-src 'self' data: blob:; media-src 'self' blob:; style-src 'self' 'unsafe-inline'; script-src 'self'; worker-src 'self' blob:; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'"


class Guard:
    """Proteções de toda requisição: origem, tamanho, erros registrados e cabeçalhos de segurança."""
    def __init__(self, app): self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http": return await self.app(scope, receive, send)
        req = Request(scope); p = scope["path"]
        if req.method not in ("GET", "HEAD", "OPTIONS") and p.startswith("/api/") and not p.startswith("/api/cron") and req.headers.get("x-lenix") != "1":
            return await JSONResponse({"detail": "Requisição recusada."}, 403)(scope, receive, send)      # impede que outro site use a sessão aberta
        ln = req.headers.get("content-length")
        if ln and ln.isdigit() and int(ln) > (800_000_000 if p.endswith("/restore") else config.MAX_UPLOAD + 1_000_000):
            return await JSONResponse({"detail": "Arquivo grande demais."}, 413)(scope, receive, send)
        https, started = is_https(req), False

        async def wrapped(m):
            nonlocal started
            if m["type"] == "http.response.start":
                started = True; h = MutableHeaders(scope=m)
                for k, v in (("X-Content-Type-Options", "nosniff"), ("Referrer-Policy", "same-origin"), ("X-Frame-Options", "DENY"), ("Permissions-Policy", "camera=(), microphone=(), geolocation=()")): h[k] = v
                if "content-security-policy" not in h: h["Content-Security-Policy"] = CSP
                if https: h["Strict-Transport-Security"] = "max-age=31536000"
                if p.startswith("/api/") and "cache-control" not in h: h["Cache-Control"] = "no-store"
            await send(m)
        try: await self.app(scope, receive, wrapped)
        except providers.NeedAI:
            if started: raise
            await JSONResponse({"detail": "Aguardando a resposta do Claude."}, 409, headers={"x-lenix-ia": "1"})(scope, receive, wrapped)
        except Exception as e:
            logging.getLogger("lenix").exception("erro na requisição"); engine.record_error(f"api:{p.split('/')[2] if p.count('/') > 1 else p}", e)
            if started: raise
            await JSONResponse({"detail": "Ocorreu um erro interno. Ele foi registrado em Sistema."}, 500)(scope, receive, wrapped)


app.add_middleware(Guard)


@app.exception_handler(RequestValidationError)
async def invalid(_, e):
    f = e.errors()[0]; loc = ".".join(str(x) for x in f["loc"][1:]); kind = f["type"]
    msg = {"missing": f"Preencha o campo {loc}.", "string_too_short": f"O campo {loc} está curto demais.", "string_too_long": f"O campo {loc} passou do limite."}.get(kind, f"Valor inválido no campo {loc}.")
    return JSONResponse({"detail": msg}, 422)


# ---------- acesso ----------
class Cred(BaseModel): email: str = Field(min_length=5, max_length=200, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$"); senha: str = Field(min_length=1, max_length=200)
class Setup(Cred): nome: str = Field(min_length=2, max_length=100); codigo: str = ""; senha: str = Field(min_length=10, max_length=200)
class Reg(Setup): empresa: str = Field(min_length=2, max_length=200); segmento: str = Field("", max_length=200); site: str = Field("", max_length=400)


def cookie(res, req, tok): res.set_cookie(COOKIE, tok, max_age=14 * 86400, httponly=True, samesite="lax", secure=is_https(req), path="/")
def me_row(u): return row(u, "id", "email", "name", "role", "client_id")


@app.get("/api/health")
def health(): return {"ok": True, "versao": config.VERSION}       # sem tocar no banco: a hospedagem chama a cada poucos segundos e o banco gratuito precisa dormir


@app.get("/api/ready")
def ready(db=Depends(get_db)): db.execute(text("SELECT 1")); return {"ok": True, "banco": True}


@app.get("/api/setup")
def setup_status(db=Depends(get_db)): return {"configurado": db.query(User).filter_by(role="owner").count() > 0, "exige_codigo": bool(config.SETUP_CODE)}


@app.post("/api/setup")
def setup(b: Setup, req: Request, res: Response, db=Depends(get_db)):
    limiter.hit("setup:" + client_ip(req), 10, 900)
    if db.query(User).filter_by(role="owner").count(): raise HTTPException(409, "A empresa já tem um proprietário.")
    import hmac
    if config.SETUP_CODE:
        if not hmac.compare_digest(b.codigo.strip().encode(), config.SETUP_CODE.encode()): raise HTTPException(403, "Código de instalação incorreto. Ele está na variável LENIX_SETUP_CODE da hospedagem.")
    elif config.ARTIFACT: pass       # página do Claude: só o dono abre o próprio navegador
    elif req.headers.get("x-forwarded-for") or client_ip(req) not in ("127.0.0.1", "::1", "testclient"): raise HTTPException(403, "Defina LENIX_SETUP_CODE na hospedagem antes de criar o proprietário.")
    u = User(email=b.email.lower(), name=b.nome, password_hash=hash_password(b.senha), role="owner"); db.add(u); db.flush(); log(db, u.name, "instalacao"); cookie(res, req, open_session(db, u, req)); return me_row(u)


@app.post("/api/login")
def login(b: Cred, req: Request, res: Response, db=Depends(get_db)):
    limiter.hit("login:" + client_ip(req), 20, 900); limiter.hit("login:" + b.email.lower() + client_ip(req), 8, 900); limiter.hit("login:" + b.email.lower(), 60, 900)
    u = db.query(User).filter_by(email=b.email.lower()).first(); ok = check_password(b.senha, u.password_hash if u else DUMMY)
    if not (u and ok and u.active): log(db, b.email[:100], "login_recusado", detail=client_ip(req)); db.commit(); raise HTTPException(401, "E-mail ou senha incorretos.")
    limiter.h.pop("login:" + b.email.lower() + client_ip(req), None); limiter.h.pop("login:" + b.email.lower(), None); limiter.h.pop("login:" + client_ip(req), None)
    log(db, u.name, "login", "usuario", u.id, client_ip(req)); cookie(res, req, open_session(db, u, req)); return me_row(u)


@app.post("/api/logout")
def logout(req: Request, res: Response, db=Depends(get_db)):
    t = req.cookies.get(COOKIE); t and db.query(UserSession).filter_by(token_hash=th(t)).delete(); db.commit(); res.delete_cookie(COOKIE, path="/"); return {"ok": True}


@app.get("/api/me")
def me(u: User = Depends(current_user)): return me_row(u)


class Pw(BaseModel): atual: str; nova: str = Field(min_length=10, max_length=200)


@app.post("/api/password")
def password(b: Pw, req: Request, res: Response, u: User = Depends(current_user), db=Depends(get_db)):
    limiter.hit(f"senha:{u.id}", 6, 900)
    if not check_password(b.atual, u.password_hash): raise HTTPException(400, "A senha atual está incorreta.")
    u.password_hash = hash_password(b.nova); db.query(UserSession).filter_by(user_id=u.id).delete(); log(db, u.name, "trocou_senha", "usuario", u.id); cookie(res, req, open_session(db, u, req)); return {"ok": True}


@app.post("/api/register")
def register(b: Reg, req: Request, res: Response, db=Depends(get_db)):
    """Cadastro público do portal. A conta nasce pendente: só o proprietário ativa."""
    limiter.hit("cadastro:" + client_ip(req), 5, 3600)
    if not db.query(User).filter_by(role="owner").count(): raise HTTPException(409, "A LENIX ainda não foi configurada.")
    if db.query(User).filter_by(email=b.email.lower()).first(): raise HTTPException(409, "Não foi possível criar a conta com este e-mail. Se ela já existe, entre com a sua senha.")
    c = Client(name=b.empresa, segment=b.segmento, website=b.site, contact_name=b.nome, contact_email=b.email.lower(), status="pendente"); db.add(c); db.flush(); db.add(Brand(client_id=c.id)); u = User(email=b.email.lower(), name=b.nome, password_hash=hash_password(b.senha), role="client", client_id=c.id); db.add(u); db.flush()
    db.add(Approval(kind="novo_cliente", title=f"Novo cliente: {c.name}", detail=f"{b.nome} ({b.email}) pediu acesso ao portal. Segmento: {b.segmento or 'não informado'}.", client_id=c.id)); engine.notify(db, f"Novo cliente pediu acesso: {c.name}", link="/aprovacoes"); log(db, u.name, "cadastro_portal", "cliente", c.id); cookie(res, req, open_session(db, u, req)); return me_row(u)


# ---------- portal do cliente: toda consulta é filtrada pelo cliente da sessão ----------
def mine(db, M, id_, u):
    o = db.get(M, id_)
    if not o or o.client_id != u.client_id: raise HTTPException(404, "Registro não encontrado.")
    return o


def active(u: User = Depends(portal_user), db=Depends(get_db)):
    if db.get(Client, u.client_id).status != "ativo": raise HTTPException(403, "Sua conta ainda não foi ativada pela LENIX.")
    return u


def client_files(db, cid):
    """O cliente só vê o que ele enviou ou o que já passou pela revisão interna."""
    post_files = {f for (f,) in db.query(Post.file_id).filter(Post.client_id == cid, Post.status.notin_(("rascunho",)), Post.file_id.isnot(None))}
    return [f for f in db.query(FileRow).filter_by(client_id=cid).order_by(FileRow.id.desc()) if f.task_id is None or f.id in post_files or (db.get(Task, f.task_id) and db.get(Task, f.task_id).status == "concluida")]


@app.get("/api/portal")
def portal(u: User = Depends(portal_user), db=Depends(get_db)):
    c = db.get(Client, u.client_id); b = db.get(Brand, c.id) or Brand(client_id=c.id); ap = []
    for a in db.query(Approval).filter_by(client_id=c.id, audience="client", status="pendente"):
        p = db.get(Post, a.payload.get("post_id", 0)); ap.append({**row(a, "id", "kind", "title", "detail", "created_at"), "post": row(p) if p else None})
    return {"cliente": row(c, "id", "name", "segment", "website", "status", "contact_name", "contact_email", "contact_phone"), "marca": {k: getattr(b, k) or ([] if k in ("colors", "allowed_topics", "forbidden_topics", "competitors") else "") for k in api.BRAND}, "aprovacoes": ap,
            "projetos": [{k: v for k, v in api.project_card(db, p).items() if k in ("id", "title", "goal", "status", "progresso", "total", "feitas", "created_at", "completed_at", "due_at")} for p in db.query(Project).filter_by(client_id=c.id).order_by(Project.id.desc())],
            "pedidos": [{**row(a, "id", "title", "detail", "status", "note", "created_at")} for a in db.query(Approval).filter_by(client_id=c.id, kind="pedido_cliente").order_by(Approval.id.desc()).limit(30)],
            "contas": [{**row(a, "id", "platform", "handle", "status", "status_note", "last_sync"), "estatisticas": ops.account_stats(db, a)} for a in db.query(Account).filter_by(client_id=c.id)], "relatorios": [row(r, "id", "title", "created_at") for r in db.query(Report).filter_by(client_id=c.id).order_by(Report.id.desc()).limit(20)],
            "arquivos": [row(f, "id", "name", "mime", "size", "created_at") for f in client_files(db, c.id)], "avisos": [row(n) for n in db.query(Notification).filter_by(client_id=c.id).order_by(Notification.id.desc()).limit(20)]}


@app.get("/api/portal/projects/{pid}")
def portal_project(pid: int, u: User = Depends(active), db=Depends(get_db)):
    p = mine(db, Project, pid, u); vis = {f.id for f in client_files(db, u.client_id)}
    return {**row(p, "id", "title", "goal", "status", "created_at", "completed_at", "due_at"), "entrega": p.final_output if p.status == "concluido" else "", "etapas": [{"titulo": t.title, "status": t.status, "fim": t.finished_at and t.finished_at.isoformat() + "Z"} for t in db.query(Task).filter_by(project_id=pid).order_by(Task.id)], "arquivos": [row(f, "id", "name", "mime", "size") for f in db.query(FileRow).filter_by(project_id=pid) if f.id in vis]}


class Req(BaseModel): tipo: str = Field(pattern="^(campanha|comercial em video|identidade visual|redes|seo|outro)$"); texto: str = Field(min_length=10, max_length=5000)


@app.post("/api/portal/requests")
def portal_request(b: Req, u: User = Depends(active), db=Depends(get_db)):
    limiter.hit(f"pedido:{u.client_id}", 10, 86400); c = db.get(Client, u.client_id); db.add(Approval(kind="pedido_cliente", title=f"{c.name} pediu: {b.tipo}", detail=b.texto, payload={"tipo": b.tipo, "texto": b.texto}, client_id=c.id)); engine.notify(db, f"Pedido de {c.name}", b.texto[:200], "/aprovacoes"); db.commit(); return {"ok": True}


@app.post("/api/portal/approvals/{aid}")
def portal_approve(aid: int, b: api.Dec, u: User = Depends(active), db=Depends(get_db)):
    a = mine(db, Approval, aid, u)
    if a.audience != "client": raise HTTPException(404, "Registro não encontrado.")
    if not b.aprovar and not b.nota.strip(): raise HTTPException(400, "Escreva o que precisa mudar.")
    try: directorate.decide(db, a, b.aprovar, b.nota, u)
    except ValueError as e: raise HTTPException(400, str(e))
    engine.notify(db, f"{u.name} {'aprovou' if b.aprovar else 'pediu ajustes em'}: {a.title}", b.nota, "/redes"); log(db, u.name, "aprovou" if b.aprovar else "pediu_ajuste", a.kind, aid); db.commit(); return {"ok": True}


@app.put("/api/portal/company")
def portal_company(b: dict = Body(...), u: User = Depends(portal_user), db=Depends(get_db)):
    c = db.get(Client, u.client_id)
    for k, n in (("name", 200), ("segment", 200), ("website", 400), ("contact_name", 200), ("contact_phone", 60)):
        if k in (b.get("cliente") or {}) and (k != "name" or str(b["cliente"][k]).strip()): setattr(c, k, str(b["cliente"][k])[:n])
    api.save_brand(db, c.id, b.get("marca") or {}); log(db, u.name, "editou", "cliente", c.id); db.commit(); return {"ok": True}


@app.post("/api/portal/accounts")
def portal_account(b: dict = Body(...), u: User = Depends(active), db=Depends(get_db)):
    if db.query(Account).filter_by(client_id=u.client_id).count() >= 12: raise HTTPException(400, "Limite de contas atingido.")
    if not str(b.get("perfil", "")).strip(): raise HTTPException(400, "Informe o perfil.")
    a = api.make_account(db, api.AccIn(cliente_id=u.client_id, plataforma=str(b.get("plataforma", "")), perfil=str(b["perfil"])[:200])); engine.notify(db, f"Nova conta para conectar: {a.handle}", f"{a.platform}, cliente {db.get(Client, u.client_id).name}", "/redes"); db.commit(); return {"ok": True}


@app.post("/api/portal/accounts/{aid}/connect")
def portal_connect(aid: int, b: api.Tok, u: User = Depends(active), db=Depends(get_db)):
    a = mine(db, Account, aid, u); from .security import encrypt
    a.token_enc = encrypt(b.token.strip()); a.external_id = b.id_externo or a.external_id; ok = social.sync(db, a); log(db, u.name, "conectou", "conta", aid, a.status); db.commit(); return {"ok": ok, "nota": a.status_note}


@app.get("/api/portal/reports/{rid}")
def portal_report(rid: int, u: User = Depends(active), db=Depends(get_db)): r = mine(db, Report, rid, u); return {"title": r.title, "texto": ops.report_text(r), "created_at": row(r)["created_at"]}


@app.post("/api/portal/files")
async def portal_upload(arquivo: UploadFile = Up(...), u: User = Depends(active), db=Depends(get_db)): limiter.hit(f"envio:{u.client_id}", 30, 86400); f = await api.save_upload(db, arquivo, u.client_id); db.commit(); return row(f, "id", "name", "size")


@app.post("/api/portal/notifications/read")
def portal_read(u: User = Depends(portal_user), db=Depends(get_db)): db.query(Notification).filter_by(client_id=u.client_id).update({"read": True}); db.commit(); return {"ok": True}


# ---------- arquivos ----------
def send(f: FileRow, req: Request, download=False, cache="private, max-age=3600"):
    raw = bytes(f.data_blob); h = {"Content-Disposition": f"{'attachment' if download or f.mime not in api.TYPES and not f.mime.startswith('image/svg') else 'inline'}; filename*=UTF-8''{quote(f.name)}", "Cache-Control": cache, "Content-Encoding": "identity", "Accept-Ranges": "bytes", "Content-Security-Policy": "sandbox; default-src 'none'; style-src 'unsafe-inline'; img-src data:"}
    rg = req.headers.get("range", "")
    if rg.startswith("bytes=") and "," not in rg:       # o Safari do iPhone só toca vídeo com respostas parciais
        try:
            a, b = rg[6:].split("-"); a, b = (int(a), int(b) if b else len(raw) - 1) if a else (max(0, len(raw) - int(b)), len(raw) - 1); b = min(b, len(raw) - 1); assert 0 <= a <= b
        except (ValueError, AssertionError): return Response(status_code=416, headers={"Content-Range": f"bytes */{len(raw)}"})
        return Response(raw[a:b + 1], 206, {**h, "Content-Range": f"bytes {a}-{b}/{len(raw)}"}, f.mime)
    return Response(raw, 200, h, f.mime)


@app.get("/api/file/{fid}")
def file_get(fid: int, req: Request, download: int = 0, u: User = Depends(current_user), db=Depends(get_db)):
    f = db.get(FileRow, fid)
    if not f or (u.role != "owner" and (f.client_id != u.client_id or f.id not in {x.id for x in client_files(db, u.client_id)})): raise HTTPException(404, "Arquivo não encontrado.")
    return send(f, req, bool(download))


@app.get("/midia/{token}/{nome}")
def public_media(token: str, nome: str, req: Request, db=Depends(get_db)):
    f = db.query(FileRow).filter_by(public_token=token).first() if len(token) > 20 else None
    if not f: raise HTTPException(404, "Não encontrado.")
    if nome.endswith(".jpg") and f.mime != "image/jpeg":        # o Instagram só aceita JPEG
        import io; from PIL import Image
        o = io.BytesIO(); Image.open(io.BytesIO(bytes(f.data_blob))).convert("RGB").save(o, "JPEG", quality=92); return Response(o.getvalue(), media_type="image/jpeg")
    return send(f, req)


# ---------- gatilho externo gratuito ----------
@app.post("/api/cron/tick")
def tick(req: Request):
    import hmac
    if not config.CRON_TOKEN or not hmac.compare_digest(req.headers.get("authorization", "").encode(), f"Bearer {config.CRON_TOKEN}".encode()): raise HTTPException(403, "Gatilho não autorizado.")
    if config.WORKER: engine.wake.set(); return {"ok": True, "modo": "trabalhador acordado"}
    n = engine.drain(20); c = autonomy.cycle(); return {"ok": True, "passos": n + engine.drain(20), "rotinas": c}


app.include_router(api.r)


@app.get("/{path:path}", include_in_schema=False)
def spa(path: str):
    if path.startswith(("api/", "midia/")): raise HTTPException(404, "Endereço não encontrado.")
    root = config.STATIC.resolve(); f = (root / path).resolve()
    if path and f.is_file() and f.is_relative_to(root): return FileResponse(f, headers={"Cache-Control": "public, max-age=31536000, immutable" if path.startswith("assets/") else "no-cache"})
    if not (root / "index.html").is_file(): return JSONResponse({"detail": "A interface ainda não foi compilada. Rode: cd frontend && npm install && npm run build"}, 503)
    return FileResponse(root / "index.html", headers={"Cache-Control": "no-cache"})
