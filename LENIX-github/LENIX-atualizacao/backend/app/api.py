"""API do proprietário."""
import csv, io
from datetime import date, datetime, timedelta
from fastapi import APIRouter, Body, Depends, File as Up, HTTPException, Request, Response, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy import Boolean, Date, DateTime, Integer, BigInteger, String, func
from . import autonomy, backup, config, directorate, engine, kinds, media, memory, ops, providers, social, tools, instagram
from .db import get_db, now, row
from .models import *
from .models import File as FileRow
from .security import decrypt, encrypt, limiter, log, owner

r = APIRouter(prefix="/api", dependencies=[Depends(owner)])
bad = lambda m, c=400: HTTPException(c, m)


def get(db, M, id_, what="Registro"):
    o = db.get(M, id_)
    if not o: raise bad(f"{what} não encontrado.", 404)
    return o


def names(db): return {a.id: {"id": a.id, "nome": a.name, "cargo": a.role, "unidade": a.unit_slug} for a in db.query(Agent.id, Agent.name, Agent.role, Agent.unit_slug)}


# ---------- estado da empresa (consultado pela interface e pelo prédio) ----------
@r.get("/state")
def state(db=Depends(get_db)):
    # só as colunas usadas: esta rota é consultada o tempo todo e o banco gratuito tem cota de tráfego
    tk = {t.id: t for t in db.query(Task.id, Task.title, Task.agent_id, Task.status).filter(Task.status.in_(ops.OPEN))}; per = {}
    for t in tk.values(): per.setdefault(t.agent_id, []).append(t)
    ag = []
    for a in db.query(Agent.id, Agent.code, Agent.name, Agent.role, Agent.unit_slug, Agent.is_director, Agent.status, Agent.current_task_id).filter_by(active=True).order_by(Agent.id):
        mine = per.get(a.id, []); cur = tk.get(a.current_task_id) if a.current_task_id else None
        st_ = a.status if a.status != "livre" else "bloqueado" if mine and all(t.status in ("bloqueada", "falhou") for t in mine) else "fila" if any(t.status in ("fila", "ajustes") for t in mine) else "livre"
        ag.append({"id": a.id, "codigo": a.code, "nome": a.name, "cargo": a.role, "unidade": a.unit_slug, "diretor": a.is_director, "estado": st_, "tarefa": {"id": cur.id, "titulo": cur.title} if cur else None, "abertas": len(mine)})
    au = kinds.setting(db, "autonomia", {"ligada": True})
    return {"unidades": [row(u) for u in db.query(Unit).filter_by(active=True).order_by(Unit.position)], "agentes": ag, "ia": providers.has_ai(db), "autonomia": au.get("ligada", True),
            "contagem": {"aprovacoes": db.query(Approval).filter_by(status="pendente", audience="owner").count(), "avisos": db.query(Notification).filter(Notification.client_id.is_(None), Notification.read.is_(False)).count(), "tarefas": dict(db.query(Task.status, func.count(Task.id)).group_by(Task.status).all()),
                         "projetos": db.query(Project).filter_by(status="ativo").count(), "clientes": db.query(Client).filter_by(status="ativo").count()}, "agora": now().isoformat() + "Z"}


@r.get("/panel")
def panel(db=Depends(get_db)):
    ev = db.query(TaskEvent, Task.title).join(Task, Task.id == TaskEvent.task_id).order_by(TaskEvent.id.desc()).limit(14).all(); n = names(db)
    return {"saude": ops.unit_health(db), "financas": ops.finance_summary(db), "eventos": [{**row(e), "tarefa": t, "agente": n.get(e.agent_id)} for e, t in ev], "contas": [{**row(a), **{k: v for k, v in ops.account_stats(db, a).items() if k != "serie"}} for a in db.query(Account)],
            "projetos": [project_card(db, p) for p in db.query(Project).filter_by(status="ativo").order_by(Project.priority, Project.id.desc()).limit(6)], "auditoria": db.query(AuditFinding).filter_by(status="aberto").count()}


def task_row(t, n=None, full=False):
    d = row(t)
    if not full: d.pop("output"); d["params"] = {k: v for k, v in (t.params or {}).items() if k in ("arquivos",)}; d["tem_entrega"] = bool(t.output)
    d["rotulo"] = kinds.K[t.kind].label if t.kind in kinds.K else t.kind
    if n is not None: d["agente"], d["revisor"] = n.get(t.agent_id), n.get(t.reviewer_id)
    return d


def project_card(db, p):
    c = dict(db.query(Task.status, func.count(Task.id)).filter_by(project_id=p.id).group_by(Task.status).all()); tot = sum(v for k, v in c.items() if k != "cancelada")
    d = row(p); d.pop("final_output"); cl = db.get(Client, p.client_id) if p.client_id else None
    return {**d, "cliente": cl.name if cl else None, "tarefas": c, "total": tot, "feitas": c.get("concluida", 0), "progresso": round(100 * c.get("concluida", 0) / tot) if tot else 0}


# ---------- organização ----------
@r.get("/units/{slug}")
def unit(slug: str, db=Depends(get_db)):
    u = get(db, Unit, slug, "Departamento"); n = names(db); h = next((x for x in ops.unit_health(db) if x["unidade"] == slug), None); perf = ops.agent_perf(db)
    return {**row(u), "saude": h, "funcionarios": [{**row(a), "desempenho": perf.get(a.id), "superior": n.get(a.boss_id)} for a in db.query(Agent).filter_by(unit_slug=slug, active=True).order_by(Agent.is_director.desc(), Agent.id)],
            "tarefas": [task_row(t, n) for t in db.query(Task).filter_by(unit_slug=slug).order_by(Task.id.desc()).limit(30)], "memoria": [row(m) for m in db.query(Memory).filter_by(scope="departamento", unit_slug=slug, status="ativa").order_by(Memory.id.desc()).limit(15)]}


@r.get("/agents/{aid}")
def agent(aid: int, db=Depends(get_db)):
    a = get(db, Agent, aid, "Funcionário"); n = names(db); u = db.get(Unit, a.unit_slug); cur = db.get(Task, a.current_task_id) if a.current_task_id else None
    ms = db.query(Message, Channel.name).join(Channel, Channel.id == Message.channel_id).filter((Message.agent_id == aid) | (Message.to_agent_id == aid)).order_by(Message.id.desc()).limit(20).all()
    return {**row(a), "area": row(u), "superior": n.get(a.boss_id), "equipe": [v for k, v in n.items() if db.get(Agent, k).boss_id == aid and db.get(Agent, k).active], "tarefa_atual": task_row(cur) if cur else None, "desempenho": ops.agent_perf(db, aid), "habilidades": [row(s) for s in db.query(AgentSkill).filter_by(agent_id=aid)],
            "tipos": [kinds.K[k].label for k in a.kinds if k in kinds.K], "tarefas": [task_row(t) for t in db.query(Task).filter_by(agent_id=aid).order_by(Task.id.desc()).limit(25)], "revisoes": [{**row(x), "tarefa": t} for x, t in db.query(Review, Task.title).join(Task, Task.id == Review.task_id).filter(Review.agent_id == aid).order_by(Review.id.desc()).limit(12)],
            "mensagens": [{**row(m), "canal": c, "de": n.get(m.agent_id), "para": n.get(m.to_agent_id)} for m, c in ms], "memorias": [row(m) for m in db.query(Memory).filter_by(scope="individual", agent_id=aid).order_by(Memory.id.desc()).limit(25)], "treinamentos": [row(t) for t in db.query(Training).filter_by(agent_id=aid).order_by(Training.id.desc())]}


class Talk(BaseModel): texto: str = Field(min_length=1, max_length=6000); cliente_id: int | None = None


def ai_error(e): return HTTPException(503, str(e))


@r.post("/agents/{aid}/talk")
def talk(aid: int, b: Talk, db=Depends(get_db), u: User = Depends(owner)):
    a = get(db, Agent, aid, "Funcionário"); ch = memory.channel(db, f"ceo-{aid}", f"CEO e {a.name}", "direto", members=[aid])
    last = db.query(Message).filter_by(channel_id=ch.id).order_by(Message.id.desc()).first()
    if not (last and last.user_id == u.id and last.body == b.texto): memory.say(db, ch, b.texto, user=u, source="humano", to=a); db.commit()
    hist = list(reversed(db.query(Message).filter_by(channel_id=ch.id).order_by(Message.id.desc()).limit(10).all())); mem = memory.search(db, b.texto, a, None, 5); ts = db.query(Task).filter_by(agent_id=aid).order_by(Task.id.desc()).limit(8).all()
    sysm = engine.persona(db, a) + "\nVocê conversa com o proprietário. Responda em até 150 palavras. Para executar trabalho novo, oriente a usar o Centro de Comando. Não diga que fez algo que não está nos registros.\nSUAS TAREFAS\n" + ("\n".join(f"- {t.title} ({t.status}): {t.output[:200]}" for t in ts) or "nenhuma") + "\nSUA MEMÓRIA\n" + ("\n".join(f"- {m.title}: {m.content[:300]}" for m in mem) or "vazia")
    db.commit()
    try: txt, eng = providers.chat(sysm, [{"role": "user" if m.user_id else "assistant", "content": m.body} for m in hist], 900, agent_id=aid)
    except providers.NoProvider as e:
        if e.code == "navegador": raise
        raise ai_error(e)
    m = memory.say(db, ch, txt, a, source="ia", motor=eng); db.commit(); return row(m)


# ---------- comando ----------
def msg_rows(db, cid, after=0, limit=80):
    n = names(db); us = {u.id: u.name for u in db.query(User)}; q = db.query(Message).filter(Message.channel_id == cid, Message.id > after).order_by(Message.id.desc()).limit(limit).all()
    return [{**row(m), "agente": n.get(m.agent_id), "usuario": us.get(m.user_id), "para": n.get(m.to_agent_id)} for m in reversed(q)]


@r.get("/command")
def command_list(db=Depends(get_db)): return msg_rows(db, memory.channel(db, "comando").id)


@r.post("/command")
def command(b: Talk, db=Depends(get_db), u: User = Depends(owner)):
    m, p = directorate.handle_order(db, b.texto.strip(), u, b.cliente_id); log(db, u.name, "ordem", "projeto", p.id if p else "", b.texto[:300]); db.commit(); return {"mensagem": row(m), "projeto": project_card(db, p) if p else None}


@r.get("/channels")
def channels(db=Depends(get_db)): return [row(c) for c in db.query(Channel).filter((Channel.last_at.isnot(None)) | (Channel.kind.in_(("empresa", "departamento")))).order_by(Channel.last_at.desc().nulls_last(), Channel.id)]


@r.get("/channels/{cid}/messages")
def channel_messages(cid: int, after: int = 0, db=Depends(get_db)): get(db, Channel, cid, "Canal"); return msg_rows(db, cid, after)


@r.post("/channels/{cid}/messages")
def channel_post(cid: int, b: Talk, db=Depends(get_db), u: User = Depends(owner)): m = memory.say(db, get(db, Channel, cid, "Canal"), b.texto, user=u, source="humano"); db.commit(); return row(m)


class MeetingIn(BaseModel): tema: str = Field(min_length=5, max_length=400); contexto: str = Field("", max_length=4000); cliente_id: int | None = None


@r.get("/meetings")
def meetings(db=Depends(get_db)):
    n = names(db); return [{**row(m), "participantes": [{**(n.get(p["agent_id"]) or {}), "papel": p["papel"]} for p in m.participants]} for m in db.query(Meeting).order_by(Meeting.id.desc()).limit(40)]


@r.post("/meetings")
def meeting_new(b: MeetingIn, db=Depends(get_db)): m = engine.create_meeting(db, b.tema, b.cliente_id, b.contexto); db.commit(); engine.wake.set(); return row(m)


# ---------- projetos e tarefas ----------
@r.get("/projects")
def projects(status: str = "", db=Depends(get_db)):
    q = db.query(Project).order_by(Project.id.desc()); return [project_card(db, p) for p in (q.filter_by(status=status) if status else q).limit(100)]


@r.get("/projects/{pid}")
def project(pid: int, db=Depends(get_db)):
    p = get(db, Project, pid, "Projeto"); n = names(db); ch = db.query(Channel).filter_by(slug=f"proj-{pid}").first()
    return {**project_card(db, p), "final_output": p.final_output, "lista": [task_row(t, n) for t in db.query(Task).filter_by(project_id=pid).order_by(Task.id)], "arquivos": [row(f) for f in db.query(FileRow).filter_by(project_id=pid).order_by(FileRow.id.desc())], "mensagens": msg_rows(db, ch.id) if ch else []}


@r.post("/projects/{pid}/cancel")
def project_cancel(pid: int, db=Depends(get_db), u: User = Depends(owner)):
    p = get(db, Project, pid, "Projeto")
    if p.status in ("concluido", "cancelado"): raise bad("O projeto já foi encerrado.")
    p.status = "cancelado"
    for t in db.query(Task).filter(Task.project_id == pid, Task.status.in_(ops.OPEN)): t.status = "cancelada"; engine.event(db, t, "cancelada", f"Projeto cancelado por {u.name}")
    db.query(Approval).filter(Approval.status == "pendente", Approval.task_id.in_(db.query(Task.id).filter_by(project_id=pid))).update({"status": "recusado", "note": "Projeto cancelado"}, synchronize_session=False); log(db, u.name, "cancelou", "projeto", pid); db.commit(); return {"ok": True}


@r.get("/tasks")
def tasks(status: str = "", unit: str = "", agent_id: int = 0, db=Depends(get_db)):
    q = db.query(Task); n = names(db)
    if status == "abertas": q = q.filter(Task.status.in_(ops.OPEN))
    elif status: q = q.filter_by(status=status)
    if unit: q = q.filter_by(unit_slug=unit)
    if agent_id: q = q.filter_by(agent_id=agent_id)
    return [task_row(t, n) for t in q.order_by(Task.id.desc()).limit(200)]


@r.get("/kinds")
def kinds_list(db=Depends(get_db)): return [{"tipo": k, "rotulo": v.label, "sem_ia": bool(v.local), "so_local": v.local_only} for k, v in kinds.K.items() if k != "consolidacao"]


class TaskIn(BaseModel):
    titulo: str = Field(min_length=3, max_length=300); tipo: str; descricao: str = Field("", max_length=8000); cliente_id: int | None = None; agente_id: int | None = None; prazo: date | None = None; prioridade: int = Field(2, ge=1, le=3); params: dict = {}


@r.post("/tasks")
def task_new(b: TaskIn, db=Depends(get_db), u: User = Depends(owner)):
    if b.tipo not in kinds.K or b.tipo == "consolidacao": raise bad("Tipo de tarefa desconhecido.")
    if b.cliente_id: get(db, Client, b.cliente_id, "Cliente")
    a = get(db, Agent, b.agente_id, "Funcionário") if b.agente_id else None
    if a and b.tipo not in a.kinds: raise bad(f"{a.name} não executa tarefas do tipo {kinds.K[b.tipo].label}.")
    P = {**directorate.extract(f"{b.titulo} {b.descricao}"), **{k: v for k, v in b.params.items() if k in ("segmento", "cidade", "url", "tema", "titulo", "texto", "chamada", "tamanho", "proporcao", "cenas", "busca", "relatorio", "lead_id", "servicos", "narracao", "variacao", "quantidade")}}
    t = engine.create_task(db, b.titulo, b.tipo, b.descricao, None, b.cliente_id, a, P, due_at=datetime.combine(b.prazo, datetime.min.time()) + timedelta(hours=23) if b.prazo else now() + timedelta(days=3), priority=b.prioridade); log(db, u.name, "criou", "tarefa", t.id, t.title); db.commit(); engine.wake.set(); return task_row(t, names(db))


@r.get("/tasks/{tid}")
def task(tid: int, db=Depends(get_db)):
    t = get(db, Task, tid, "Tarefa"); n = names(db); p = db.get(Project, t.project_id) if t.project_id else None; cl = db.get(Client, t.client_id) if t.client_id else None
    return {**task_row(t, n, True), "projeto": {"id": p.id, "titulo": p.title} if p else None, "cliente": {"id": cl.id, "nome": cl.name} if cl else None, "cenas": scenes_of(db, t), "clipes": t.params.get("clipes") or {}, "dependencias": [task_row(x) for x in db.query(Task).filter(Task.id.in_(t.depends_on or [0]))], "eventos": [{**row(e), "agente": n.get(e.agent_id)} for e in db.query(TaskEvent).filter_by(task_id=tid).order_by(TaskEvent.id)],
            "revisoes": [{**row(x), "revisor": n.get(x.reviewer_id)} for x in db.query(Review).filter_by(task_id=tid).order_by(Review.id)], "arquivos": [row(f) for f in db.query(FileRow).filter_by(task_id=tid)]}


def scenes_of(db, t):
    if t.kind != "video": return []
    for d in db.query(Task).filter(Task.id.in_(t.depends_on or [0])).order_by(Task.id):
        if d.params.get("cenas"): return d.params["cenas"][:10]
    return (t.params.get("cenas") or [])[:10]


def video_task(db, tid):
    t = get(db, Task, tid, "Tarefa")
    if t.kind != "video": raise bad("Esta tarefa não é de vídeo.")
    if t.status == "executando": raise bad("O vídeo está sendo montado agora. Tente de novo em instantes.")
    return t


@r.post("/tasks/{tid}/clips/{n}")
async def clip_up(tid: int, n: int, arquivo: UploadFile = Up(...), db=Depends(get_db), u: User = Depends(owner)):
    """Recebe o clipe de uma cena, gerado fora da LENIX (por exemplo, no aplicativo do Gemini)."""
    t = video_task(db, tid)
    if not 0 <= n < len(scenes_of(db, t)): raise bad("Essa cena não existe no roteiro.")
    if arquivo.content_type != "video/mp4": raise bad("Envie o clipe em MP4.")
    f = await save_upload(db, arquivo, t.client_id); f.task_id, f.project_id, f.name = tid, t.project_id, f"Clipe da cena {n + 1}.mp4"; old = (t.params.get("clipes") or {}).get(str(n))
    if old and (o := db.get(FileRow, old)): db.delete(o)
    t.params = {**t.params, "clipes": {**(t.params.get("clipes") or {}), str(n): f.id}}; log(db, u.name, "enviou_clipe", "tarefa", tid, f"cena {n + 1}"); db.commit(); return {"clipes": t.params["clipes"]}


@r.delete("/tasks/{tid}/clips/{n}")
def clip_del(tid: int, n: int, db=Depends(get_db)):
    t = video_task(db, tid); c = dict(t.params.get("clipes") or {}); fid = c.pop(str(n), None)
    if fid and (o := db.get(FileRow, fid)): db.delete(o)
    t.params = {**t.params, "clipes": c}; db.commit(); return {"clipes": c}


class Mount(BaseModel): som_clipes: bool = True


@r.post("/tasks/{tid}/mount")
def mount(tid: int, b: Mount, db=Depends(get_db), u: User = Depends(owner)):
    """Monta de novo com os clipes. A versão nova passa pela revisão como qualquer entrega."""
    t = video_task(db, tid)
    if not scenes_of(db, t): raise bad("Falta o roteiro deste vídeo.")
    if t.status == "cancelada": raise bad("A tarefa foi cancelada.")
    db.query(Approval).filter_by(task_id=tid, status="pendente").update({"status": "recusado", "note": "Substituída por nova montagem"})
    t.params = {**t.params, "som_clipes": b.som_clipes}; t.status, t.revisions, t.attempts, t.next_run_at, t.finished_at, t.blocked_reason, t.lease_until = "fila", 0, 0, now(), None, "", None
    engine.event(db, t, "repetir", f"{u.name} pediu nova montagem com {len(t.params.get('clipes') or {})} clipe(s)"); db.commit(); engine.wake.set(); return task_row(t, names(db))


class Act(BaseModel): acao: str; agente_id: int | None = None; nota: str = ""


@r.post("/tasks/{tid}/action")
def task_action(tid: int, b: Act, db=Depends(get_db), u: User = Depends(owner)):
    t = get(db, Task, tid, "Tarefa")
    if b.acao == "repetir":
        if t.status not in ("bloqueada", "falhou"): raise bad("Só tarefas bloqueadas ou com falha podem ser repetidas.")
        t.status, t.attempts, t.next_run_at, t.blocked_reason = "fila", 0, now(), ""
    elif b.acao == "cancelar":
        if t.status not in ops.OPEN: raise bad("A tarefa já foi encerrada.")
        t.status = "cancelada"; db.query(Approval).filter_by(task_id=tid, status="pendente").update({"status": "recusado", "note": "Tarefa cancelada"})
    elif b.acao == "reatribuir":
        a = get(db, Agent, b.agente_id or 0, "Funcionário")
        if t.kind not in a.kinds: raise bad(f"{a.name} não executa este tipo de tarefa.")
        if t.status in ("executando", "concluida", "cancelada"): raise bad("Não é possível reatribuir agora.")
        t.agent_id, t.unit_slug = a.id, a.unit_slug; x = engine.pick_reviewer(db, t); t.reviewer_id = x.id if x else None
    else: raise bad("Ação desconhecida.")
    engine.event(db, t, b.acao, f"{u.name}. {b.nota}"); log(db, u.name, b.acao, "tarefa", tid); db.commit(); engine.wake.set(); return task_row(t, names(db))


@r.get("/approvals")
def approvals(status: str = "pendente", db=Depends(get_db)):
    n = names(db); out = []
    for a in db.query(Approval).filter_by(status=status, audience="owner").order_by(Approval.id.desc()).limit(100):
        t = db.get(Task, a.task_id) if a.task_id else None; cl = db.get(Client, a.client_id) if a.client_id else None; x = {**row(a), "agente": n.get(a.requested_by), "cliente": cl.name if cl else None}
        if t: x["entrega"], x["arquivos"] = t.output, [row(f) for f in db.query(FileRow).filter_by(task_id=t.id)]
        if a.kind == "proposta_interna" and (p := db.get(Proposal, a.payload["id"])): x["proposta"] = row(p)
        if a.kind == "publicacao" and (p := db.get(Post, a.payload["post_id"])): x["post"] = row(p)
        out.append(x)
    return out


class Dec(BaseModel): aprovar: bool; nota: str = Field("", max_length=4000)


@r.post("/approvals/{aid}")
def approve(aid: int, b: Dec, db=Depends(get_db), u: User = Depends(owner)):
    a = get(db, Approval, aid, "Aprovação")
    if a.audience != "owner": raise bad("Esta decisão cabe ao cliente.", 403)
    try: directorate.decide(db, a, b.aprovar, b.nota, u)
    except ValueError as e: raise bad(str(e))
    log(db, u.name, "aprovou" if b.aprovar else "recusou", a.kind, aid, a.title); db.commit(); return row(a)


# ---------- memória ----------
@r.get("/memory")
def mem_list(q: str = "", scope: str = "", db=Depends(get_db)):
    x = db.query(Memory).filter(Memory.status != "arquivada")
    if scope: x = x.filter_by(scope=scope)
    rows_ = x.order_by(Memory.id.desc()).limit(3000).all(); res = memory.search(db, q, rows=rows_, limit=60) if q else rows_[:100]; n = names(db); cl = {c.id: c.name for c in db.query(Client)}
    return [{**row(m), "agente": n.get(m.agent_id), "cliente": cl.get(m.client_id)} for m in res]


class MemIn(BaseModel): titulo: str = Field(min_length=3, max_length=300); conteudo: str = Field(min_length=3, max_length=20000); escopo: str = "coletiva"; unidade: str = ""; etiquetas: list[str] = []


@r.post("/memory")
def mem_new(b: MemIn, db=Depends(get_db), u: User = Depends(owner)):
    if b.escopo not in ("coletiva", "departamento"): raise bad("Escolha memória coletiva ou de um departamento.")
    if b.escopo == "departamento": get(db, Unit, b.unidade, "Departamento")
    m = memory.remember(db, b.escopo, b.titulo, b.conteudo, "conhecimento", unit=b.unidade, tags=b.etiquetas); db.commit(); return row(m)


@r.delete("/memory/{mid}")
def mem_archive(mid: int, db=Depends(get_db)): get(db, Memory, mid).status = "arquivada"; db.commit(); return {"ok": True}


# ---------- cadastros simples ----------
CRUD = {  # nome: (modelo, campos editáveis, pode excluir)
 "clients": (Client, "name segment website contact_name contact_email contact_phone status notes", 0), "leads": (Lead, "company segment city website contact stage value_cents source notes next_action next_at agent_id", 1), "contracts": (Contract, "client_id service monthly_cents status start end", 1),
 "finance": (Finance, "kind nature amount_cents category description client_id project_id date evidence", 1), "posts": (Post, "client_id account_id title format caption hashtags idea file_id experiment_id variant scheduled_at metrics", 1), "experiments": (Experiment, "client_id title hypothesis metric variants", 1),
 "ads": (AdCampaign, "client_id name platform objective audience budget_cents status impressions clicks conversions spend_cents revenue_cents", 1), "competitors": (Competitor, "client_id name url youtube notes", 1), "findings": (Finding, "lab title content url status client_id", 1)}
ENUM = {("leads", "stage"): ["novo", "qualificado", "contato", "proposta", "negociacao", "ganho", "perdido"], ("finance", "kind"): ["receita", "despesa"], ("finance", "nature"): ["real", "previsto", "estimado"], ("clients", "status"): ["pendente", "ativo", "pausado", "encerrado"], ("contracts", "status"): ["ativo", "pausado", "encerrado"],
        ("findings", "status"): ["hipotese", "em_teste", "comprovado", "descartado"], ("findings", "lab"): ["inovacao", "viral", "negocios", "concorrencia", "distribuicao", "pesquisa"], ("experiments", "metric"): ["retention", "views", "likes", "comments", "shares", "saves"], ("posts", "format"): ["imagem", "video", "reels", "story", "texto"], ("ads", "status"): ["plano", "ativa", "pausada", "encerrada"]}
REQUIRED = {"clients": "name", "leads": "company", "contracts": "service", "finance": "description", "posts": "caption", "experiments": "title", "ads": "name", "competitors": "name", "findings": "title"}


def coerce(name, M, fields, data):
    out = {}
    for k, v in data.items():
        if k not in fields: continue
        c = M.__table__.c[k]; t = c.type
        try:
            if v == "" and (c.nullable or isinstance(t, (Integer, Date, DateTime))): v = None
            if v is None: pass
            elif isinstance(t, Boolean): v = bool(v)
            elif isinstance(t, (Integer, BigInteger)): v = int(v)
            elif isinstance(t, DateTime): v = datetime.fromisoformat(str(v).replace("Z", "+00:00")); v = v.astimezone(__import__("datetime").timezone.utc).replace(tzinfo=None) if v.tzinfo else v
            elif isinstance(t, Date): v = date.fromisoformat(str(v)[:10])
            elif isinstance(t, String):
                v = str(v)
                if len(v) > (getattr(t, "length", None) or 30000): raise ValueError
        except (ValueError, TypeError): raise bad(f"Valor inválido no campo {k}.")
        if (name, k) in ENUM and v not in ENUM[(name, k)]: raise bad(f"Valor inválido no campo {k}.")
        if v is None and not c.nullable: continue
        if isinstance(v, int) and k.endswith("_cents") and v < 0: raise bad("Valores não podem ser negativos.")
        if v is not None and k.endswith("_id") and k in ("client_id", "project_id"): pass
        out[k] = v
    return out


def crud(name):
    if name not in CRUD: raise bad("Recurso desconhecido.", 404)
    M, f, d = CRUD[name]; return M, f.split(), d


def fresh_data(db):
    """Chegou informação nova: tarefas paradas por falta de dado voltam para a fila."""
    engine.unblock(db, ("dado",)); db.commit()


def rules(db, name, d, old=None):
    g = lambda k: d.get(k, getattr(old, k, None) if old else None)
    if name != "findings" and "client_id" in CRUD[name][1] and name in ("contracts", "posts", "ads", "competitors") and not g("client_id"): raise bad("Escolha o cliente.")
    if g("client_id") and "client_id" in d: get(db, Client, d["client_id"], "Cliente")
    if name == "finance":
        if not g("amount_cents"): raise bad("Informe o valor.")
        if g("nature") == "real" and not (g("evidence") or "").strip(): raise bad("Um valor real exige comprovante: número da nota, recibo ou referência do pagamento.")
        if not g("kind"): raise bad("Escolha receita ou despesa.")
    if name == "posts":
        if g("account_id") and get(db, Account, g("account_id"), "Conta").client_id != g("client_id"): raise bad("A conta pertence a outro cliente.")
        if g("file_id") and get(db, FileRow, g("file_id"), "Arquivo").client_id not in (None, g("client_id")): raise bad("O arquivo pertence a outro cliente.")
        if old and old.status in ("publicado",) and set(d) - {"metrics", "experiment_id", "variant"}: raise bad("Uma publicação feita só aceita métricas.")
    if name == "experiments" and "variants" in d and len({v.get("name") for v in d["variants"] or [] if v.get("name")}) < 2: raise bad("Cadastre pelo menos duas versões com nomes diferentes.")


@r.get("/r/{name}")
def r_list(name: str, client_id: int = 0, db=Depends(get_db)):
    M, f, _ = crud(name); q = db.query(M); q = q.filter_by(client_id=client_id) if client_id and "client_id" in M.__table__.c else q
    cl = {c.id: c.name for c in db.query(Client)} if "client_id" in M.__table__.c else {}; out = [{**row(o), **({"cliente": cl.get(o.client_id)} if cl else {})} for o in q.order_by(M.id.desc()).limit(500)]
    if name == "experiments":
        for o in out: o["resultado"] = ops.experiment_result(db, db.get(Experiment, o["id"]))
    return out


@r.post("/r/{name}")
def r_new(name: str, b: dict = Body(...), db=Depends(get_db), u: User = Depends(owner)):
    M, f, _ = crud(name); d = coerce(name, M, f, b)
    if not str(d.get(REQUIRED[name]) or "").strip(): raise bad("Preencha o campo principal.")
    rules(db, name, d); o = M(**d)
    if name == "finance": o.created_by = u.name
    db.add(o); db.flush()
    if name == "clients": db.add(Brand(client_id=o.id))
    log(db, u.name, "criou", name, o.id); db.commit(); fresh_data(db); return row(o)


@r.patch("/r/{name}/{oid}")
def r_edit(name: str, oid: int, b: dict = Body(...), db=Depends(get_db), u: User = Depends(owner)):
    M, f, _ = crud(name); o = get(db, M, oid); d = coerce(name, M, f, b); rules(db, name, d, o); before = {k: str(getattr(o, k))[:60] for k in d}
    if name == "posts" and o.status in ("aprovado", "programado") and set(d) & {"caption", "file_id", "hashtags", "account_id"}: o.status = "rascunho"     # conteúdo mudou depois da aprovação: precisa aprovar de novo
    for k, v in d.items(): setattr(o, k, v)
    if name == "leads":
        o.updated_at = now()
        if "stage" in d and before["stage"] != d["stage"]:
            db.add(LeadActivity(lead_id=oid, kind="estagio", body=f"{before['stage']} → {d['stage']}", author=u.name))
            if d["stage"] == "ganho" and not o.client_id:
                c = Client(name=o.company, segment=o.segment, website=o.website, contact_phone=o.contact[:60]); db.add(c); db.flush(); db.add(Brand(client_id=c.id)); o.client_id = c.id
    log(db, u.name, "editou", name, oid, f"antes: {before}"); db.commit(); fresh_data(db); return row(o)


@r.delete("/r/{name}/{oid}")
def r_del(name: str, oid: int, db=Depends(get_db), u: User = Depends(owner)):
    M, f, ok = crud(name); o = get(db, M, oid)
    if not ok: raise bad("Este cadastro não pode ser excluído. Altere o status para encerrado.")
    if name == "posts" and o.status == "publicado": raise bad("O histórico de publicações não pode ser excluído.")
    log(db, u.name, "excluiu", name, oid, str({k: str(v)[:80] for k, v in row(o).items()})); db.delete(o); db.commit(); return {"ok": True}


@r.get("/leads/{lid}/activities")
def lead_act(lid: int, db=Depends(get_db)): return [row(a) for a in db.query(LeadActivity).filter_by(lead_id=lid).order_by(LeadActivity.id.desc())]


@r.post("/leads/{lid}/activities")
def lead_act_new(lid: int, b: Talk, db=Depends(get_db), u: User = Depends(owner)): get(db, Lead, lid).updated_at = now(); a = LeadActivity(lead_id=lid, body=b.texto, author=u.name); db.add(a); db.commit(); return row(a)


# ---------- clientes ----------
BRAND = [c.key for c in Brand.__table__.c if c.key not in ("client_id", "updated_at")]


def save_brand(db, cid, b):
    x = db.get(Brand, cid) or Brand(client_id=cid); db.add(x)
    for k in BRAND:
        if k in b:
            lst = isinstance(Brand.__table__.c[k].type, JSON); v = b[k]
            v = [str(i).strip()[:200] for i in (v if isinstance(v, list) else str(v).split(",")) if str(i).strip()][:40] if lst else str(v)[:5000]
            if k == "colors": v = ["#" + i.lstrip("#").upper() for i in v if media.is_hex(i)]
            setattr(x, k, v)
    x.updated_at = now(); db.flush(); return x


@r.get("/clients/{cid}")
def client(cid: int, db=Depends(get_db)):
    c = get(db, Client, cid, "Cliente"); b = db.get(Brand, cid) or Brand(client_id=cid)
    return {**row(c), "marca": {k: getattr(b, k) or ([] if k in ("colors", "allowed_topics", "forbidden_topics", "competitors") else "") for k in BRAND}, "projetos": [project_card(db, p) for p in db.query(Project).filter_by(client_id=cid).order_by(Project.id.desc())], "contas": [row(a) for a in db.query(Account).filter_by(client_id=cid)],
            "contratos": [row(x) for x in db.query(Contract).filter_by(client_id=cid)], "arquivos": [row(f) for f in db.query(FileRow).filter_by(client_id=cid).order_by(FileRow.id.desc()).limit(60)], "usuarios": [row(u, "id", "name", "email", "active", "last_login") for u in db.query(User).filter_by(client_id=cid)]}


@r.put("/clients/{cid}/brand")
def brand_put(cid: int, b: dict = Body(...), db=Depends(get_db), u: User = Depends(owner)): get(db, Client, cid, "Cliente"); save_brand(db, cid, b); log(db, u.name, "editou", "marca", cid); db.commit(); return {"ok": True}


# ---------- redes sociais ----------
class AccIn(BaseModel): cliente_id: int; plataforma: str; perfil: str = Field(min_length=1, max_length=200); id_externo: str = ""


def account_row(db, a, n=None):
    s = ops.account_stats(db, a); cl = db.get(Client, a.client_id); t0 = now(); n = n or names(db); posts = db.query(Post.status, func.count(Post.id)).filter_by(account_id=a.id).group_by(Post.status).all(); pc = dict(posts)
    resp = [x for x in n.values() if x["cargo"] in ({"instagram": ["Gestora de Instagram e Facebook"], "facebook": ["Gestora de Instagram e Facebook"]}.get(a.platform, ["Gestor de TikTok e YouTube"]) + ["Gestora de Comunidade"])]
    return {**row(a), "cliente": cl.name, "tem_token": bool(a.token_enc), "responsaveis": resp, "capacidades": {k: {"estado": v[0], "nota": v[1]} for k, v in social.CAPS[a.platform].items()}, "estatisticas": s, "programadas": pc.get("programado", 0), "publicadas": pc.get("publicado", 0),
            "comentarios_pendentes": db.query(Interaction).filter_by(account_id=a.id, kind="comentario", status="pendente").count(), "mensagens_pendentes": db.query(Interaction).filter_by(account_id=a.id, kind="mensagem", status="pendente").count()}


@r.get("/accounts")
def accounts(db=Depends(get_db)): n = names(db); return [account_row(db, a, n) for a in db.query(Account).order_by(Account.id)]


def make_account(db, b: AccIn):
    if b.plataforma not in social.CAPS: raise bad("Plataforma desconhecida.")
    h = b.perfil.strip().lstrip("@")
    if db.query(Account).filter_by(client_id=b.cliente_id, platform=b.plataforma, handle=h).first(): raise bad("Esta conta já está cadastrada.")
    a = Account(client_id=b.cliente_id, platform=b.plataforma, handle=h, external_id=b.id_externo.strip(), status="manual" if b.plataforma == "outra" else "aguardando", status_note="Aguardando autorização da plataforma"); db.add(a); db.flush(); db.add(Goal(account_id=a.id)); db.flush(); return a


@r.post("/accounts")
def account_new(b: AccIn, db=Depends(get_db)): get(db, Client, b.cliente_id, "Cliente"); a = make_account(db, b); db.commit(); return account_row(db, a)


class IgApp(BaseModel): app_id: str = Field("", max_length=30); segredo: str = Field("", max_length=200); config_id: Optional[str] = Field(None, max_length=30)
class IgGo(BaseModel): cliente_id: int; conta_id: Optional[int] = None


def base_of(req: Request):
    """Endereço público visto pelo navegador (o Render informa https no x-forwarded-proto)."""
    proto = req.headers.get("x-forwarded-proto", req.url.scheme).split(",")[0].strip(); return f"{proto}://{req.headers.get('host', req.url.netloc)}"


@r.get("/instagram")
def ig_status(req: Request, db=Depends(get_db)): return instagram.status(db, base_of(req))


@r.put("/instagram")
def ig_app(b: IgApp, req: Request, db=Depends(get_db), u: User = Depends(owner)):
    try: instagram.save_creds(db, b.app_id, b.segredo, b.config_id)
    except instagram.IgError as e: raise bad(str(e))
    log(db, u.name, "editou", "app_instagram"); db.commit(); return instagram.status(db, base_of(req))


@r.post("/instagram/conectar")
def ig_go(b: IgGo, req: Request, db=Depends(get_db)):
    try: url = instagram.start(db, b.cliente_id, b.conta_id, base_of(req))
    except instagram.IgError as e: raise bad(str(e))
    db.commit(); return {"url": url}


@r.get("/instagram/retorno", include_in_schema=False)
def ig_back(req: Request, code: str = "", state: str = "", error: str = "", error_reason: str = "", db=Depends(get_db), u: User = Depends(owner)):
    from fastapi.responses import RedirectResponse
    from urllib.parse import quote
    if error:
        s = dict(kinds.setting(db, "ig_estados")); s.pop(state, None); db.merge(Setting(key="ig_estados", value=s)); db.commit()
        return RedirectResponse("/redes?instagram=erro&msg=" + quote("Você cancelou o login no Instagram." if error_reason == "user_denied" or error == "access_denied" else f"O Instagram recusou: {error}"), 303)
    try: a = instagram.finish(db, code, state, base_of(req), u.name); db.commit()
    except instagram.IgError as e:
        db.commit(); return RedirectResponse("/redes?instagram=erro&msg=" + quote(str(e)), 303)
    return RedirectResponse("/redes?instagram=ok&msg=" + quote(f"@{a.handle} conectado. A equipe já pode usar este Instagram."), 303)


class Tok(BaseModel): token: str = Field(min_length=8, max_length=4000); id_externo: str = ""


@r.post("/accounts/{aid}/connect")
def account_connect(aid: int, b: Tok, db=Depends(get_db), u: User = Depends(owner)): a = get(db, Account, aid, "Conta"); a.token_enc = encrypt(b.token.strip()); a.external_id = b.id_externo.strip() or a.external_id; social.sync(db, a); log(db, u.name, "conectou", "conta", aid, a.status); db.commit(); return account_row(db, a)


@r.post("/accounts/{aid}/sync")
def account_sync(aid: int, db=Depends(get_db)): a = get(db, Account, aid, "Conta"); social.sync(db, a); db.commit(); return account_row(db, a)


@r.delete("/accounts/{aid}/token")
def account_off(aid: int, db=Depends(get_db), u: User = Depends(owner)): a = get(db, Account, aid, "Conta"); a.token_enc, a.status, a.status_note = "", "aguardando", "Desconectada"; log(db, u.name, "desconectou", "conta", aid); db.commit(); return {"ok": True}


class MetIn(BaseModel): dia: date; followers: int = Field(ge=0, le=10**10); posts: int = Field(0, ge=0); views: int = Field(0, ge=0); reach: int = Field(0, ge=0); likes: int = Field(0, ge=0); comments: int = Field(0, ge=0); shares: int = Field(0, ge=0); conversions: int = Field(0, ge=0)


@r.post("/accounts/{aid}/metrics")
def metric_new(aid: int, b: MetIn, db=Depends(get_db)):
    a = get(db, Account, aid, "Conta")
    if b.dia > ops.local_today(): raise bad("Não é possível registrar métricas de um dia futuro.")
    v = b.model_dump(); social.put_metric(db, a, v.pop("dia"), "manual", **v); a.status = "manual" if a.status == "aguardando" else a.status
    for m in ops.check_milestones(db, a): engine.notify(db, f"{a.handle} passou de {ops.num(m)} seguidores", link="/crescimento")
    db.commit(); fresh_data(db); return account_row(db, a)


@r.post("/accounts/{aid}/metrics/csv")
async def metric_csv(aid: int, arquivo: UploadFile = Up(...), db=Depends(get_db)):
    a = get(db, Account, aid, "Conta"); txt = (await arquivo.read(2_000_000)).decode("utf-8-sig", "replace"); rd = csv.DictReader(io.StringIO(txt), delimiter=";" if txt.split("\n")[0].count(";") > txt.split("\n")[0].count(",") else ",")
    MAP = {"dia": "dia", "data": "dia", "date": "dia", "seguidores": "followers", "followers": "followers", "visualizacoes": "views", "views": "views", "alcance": "reach", "reach": "reach", "curtidas": "likes", "likes": "likes", "comentarios": "comments", "comments": "comments", "compartilhamentos": "shares", "shares": "shares", "publicacoes": "posts", "posts": "posts", "conversoes": "conversions"}; n, errs = 0, []
    for i, l in enumerate(rd, 2):
        d = {MAP[memory.norm(k.strip())]: (v or "").strip() for k, v in l.items() if k and memory.norm(k.strip()) in MAP and isinstance(v, str)}
        try:
            s = d.pop("dia"); day = date.fromisoformat(s) if "-" in s else datetime.strptime(s, "%d/%m/%Y").date(); vals = {k: int(v.replace(".", "").replace(" ", "") or 0) for k, v in d.items()}
            if "followers" not in vals or day > ops.local_today() or min(vals.values()) < 0: raise ValueError
        except (KeyError, ValueError): errs.append(i); continue
        social.put_metric(db, a, day, "csv", **vals); n += 1
    if not n: raise bad("Nenhuma linha válida. Use as colunas dia e seguidores.")
    a.status = "manual" if a.status == "aguardando" else a.status; ops.check_milestones(db, a); db.commit(); fresh_data(db); return {"importadas": n, "linhas_com_erro": errs[:20]}


@r.post("/posts/{pid}/{acao}")
def post_action(pid: int, acao: str, b: dict = Body({}), db=Depends(get_db), u: User = Depends(owner)):
    p = get(db, Post, pid, "Publicação")
    if acao == "enviar-aprovacao":
        if p.status not in ("rascunho", "recusado", "erro"): raise bad("Esta publicação não está em rascunho.")
        who = "client" if b.get("cliente") and db.query(User).filter_by(client_id=p.client_id, active=True).first() else "owner"
        if b.get("cliente") and who == "owner": raise bad("Este cliente ainda não tem acesso ao portal.")
        p.status = "aprovacao"; db.add(Approval(kind="publicacao", title=f"Publicação: {p.title or p.caption[:60]}", detail=p.caption, payload={"post_id": p.id}, audience=who, client_id=p.client_id))
        if who == "client": engine.notify(db, "Há um conteúdo para você aprovar", p.title, "/portal", p.client_id)
    elif acao == "aprovar":
        if p.status in ("publicado",): raise bad("Já publicada.")
        db.query(Approval).filter(Approval.kind == "publicacao", Approval.status == "pendente").filter(Approval.client_id == p.client_id).all()
        for a in db.query(Approval).filter_by(kind="publicacao", status="pendente", client_id=p.client_id):
            if a.payload.get("post_id") == p.id: a.status, a.decided_by, a.decided_at = "aprovado", u.id, now()
        p.status = "programado" if p.scheduled_at and p.scheduled_at > now() else "aprovado"; engine.wake.set()
    elif acao == "publicar":
        try: social.publish(db, p, u.name)
        except social.SocialError as e: raise bad(str(e))
    elif acao == "marcar-publicado":
        if p.status not in ("aprovado", "programado", "erro"): raise bad("Aprove o conteúdo antes de publicar.")
        if not str(b.get("url", "")).startswith("http"): raise bad("Informe o endereço da publicação como comprovante.")
        p.status, p.url, p.published_at, p.published_via, p.error = "publicado", str(b["url"])[:500], now(), "manual", ""
    else: raise bad("Ação desconhecida.", 404)
    log(db, u.name, acao, "post", pid); db.commit(); return row(p)


@r.get("/interactions")
def interactions(db=Depends(get_db)):
    ac = {a.id: a for a in db.query(Account)}; return [{**row(i), "conta": ac[i.account_id].handle, "plataforma": ac[i.account_id].platform} for i in db.query(Interaction).order_by(Interaction.id.desc()).limit(200)]


class IntIn(BaseModel): conta_id: int; autor: str = Field("", max_length=200); texto: str = Field(min_length=1, max_length=2000); tipo: str = "comentario"


@r.post("/interactions")
def inter_new(b: IntIn, db=Depends(get_db)): get(db, Account, b.conta_id, "Conta"); i = Interaction(account_id=b.conta_id, author=b.autor, text=b.texto, kind="mensagem" if b.tipo == "mensagem" else "comentario", category=tools.classify(b.texto)); db.add(i); db.commit(); return row(i)


@r.post("/accounts/{aid}/comments")
def inter_pull(aid: int, db=Depends(get_db)):
    try: n = social.pull_comments(db, get(db, Account, aid, "Conta"))
    except social.SocialError as e: raise bad(str(e))
    db.commit(); return {"novos": n}


@r.patch("/interactions/{iid}")
def inter_edit(iid: int, b: dict = Body(...), db=Depends(get_db), u: User = Depends(owner)):
    i = get(db, Interaction, iid)
    if "reply" in b: i.reply = str(b["reply"])[:1000]; i.status = "aprovacao" if i.status == "pendente" else i.status
    if b.get("acao") == "aprovar":
        if not i.reply.strip(): raise bad("Escreva a resposta antes de aprovar.")
        i.status = "aprovada"
    elif b.get("acao") == "ignorar": i.status = "ignorada"
    elif b.get("acao") == "marcar-respondida": i.status = "respondida"
    elif b.get("acao") == "enviar":
        try: social.send_reply(db, i, u.name)
        except social.SocialError as e: raise bad(str(e))
    elif b.get("acao") == "virar-lead":
        a = db.get(Account, i.account_id); l = Lead(company=i.author or "Contato da rede social", source=f"{a.platform} @{a.handle}", notes=i.text, next_action="Responder e qualificar"); db.add(l)
    db.commit(); return row(i)


# ---------- crescimento, simulador, laboratórios ----------
@r.get("/growth")
def growth(db=Depends(get_db)): return [{**ops.goal_view(db, a), "cliente": db.get(Client, a.client_id).name} for a in db.query(Account)]


class GoalIn(BaseModel): target: int = Field(1_000_000, ge=1, le=10**9); step_target: int = Field(0, ge=0); step_due: date | None = None; strategy: str = Field("", max_length=8000)


@r.put("/growth/{aid}")
def growth_set(aid: int, b: GoalIn, db=Depends(get_db)):
    get(db, Account, aid, "Conta"); g = db.query(Goal).filter_by(account_id=aid).first() or Goal(account_id=aid); db.add(g)
    for k, v in b.model_dump().items(): setattr(g, k, v)
    db.commit(); return ops.goal_view(db, db.get(Account, aid))


class SimIn(BaseModel): pergunta: str = Field(min_length=3, max_length=400); dias: int = Field(90, ge=7, le=730); cliente_id: int | None = None; opcoes: list[dict] = Field(min_length=1, max_length=5)


@r.get("/simulations/base/{aid}")
def sim_base(aid: int, db=Depends(get_db)):
    """Premissas iniciais extraídas das medições da conta, quando existem."""
    a = get(db, Account, aid, "Conta"); ps = [p for p in db.query(Post).filter_by(account_id=aid, status="publicado") if (p.metrics or {}).get("views")]; s = ops.account_stats(db, a)
    if len(ps) < 3: return {"ok": False, "motivo": "São necessárias 3 publicações com visualizações registradas para usar dados reais."}
    v = sorted(float(p.metrics["views"]) for p in ps); conv = None
    if s["crescimento_periodo"] and s["visualizacoes"]: c = 100 * s["crescimento_periodo"] / s["visualizacoes"]; conv = [round(c * .5, 3), round(c, 3), round(c * 1.6, 3)]
    return {"ok": True, "views_por_post": [v[0], v[len(v) // 2], v[-1]], "conversao_pct": conv, "amostra": len(v)}


@r.post("/simulations")
def sim(b: SimIn, db=Depends(get_db)):
    for o in b.opcoes:
        if not str(o.get("nome", "")).strip(): raise bad("Dê um nome a cada opção.")
        for k in ("posts_semana", "views_por_post", "conversao_pct", "horas_por_post"):
            try: v = [float(x) for x in o[k]]; assert len(v) == 3 and 0 <= v[0] <= v[1] <= v[2] < 1e10
            except (KeyError, TypeError, ValueError, AssertionError): raise bad(f"Em \"{o.get('nome')}\", informe mínimo, provável e máximo em ordem crescente.")
            o[k] = v
    res = ops.simulate(b.opcoes, b.dias); s = Simulation(question=b.pergunta, client_id=b.cliente_id, options=b.opcoes, assumptions={"dias": b.dias}, results=res); db.add(s); db.commit(); return row(s)


@r.get("/simulations")
def sims(db=Depends(get_db)): return [row(s) for s in db.query(Simulation).order_by(Simulation.id.desc()).limit(30)]


class TrIn(BaseModel): agente_id: int; habilidade: str = Field(min_length=3, max_length=200); dificuldade: str = Field("", max_length=2000)


@r.get("/trainings")
def trainings(db=Depends(get_db)): n = names(db); return [{**row(t), "agente": n.get(t.agent_id), "avaliador": n.get(t.evaluator_id), "etapas": engine.STEPS} for t in db.query(Training).order_by(Training.id.desc()).limit(60)]


@r.post("/trainings")
def training_new(b: TrIn, db=Depends(get_db)): t = engine.create_training(db, get(db, Agent, b.agente_id, "Funcionário"), b.habilidade, b.dificuldade); db.commit(); engine.wake.set(); return row(t)


@r.get("/repos")
def repos(db=Depends(get_db)): return [row(x) for x in db.query(SkillRepo).order_by(SkillRepo.id.desc())]


class RepoIn(BaseModel): repo: str; finalidade: str = ""


@r.post("/repos")
def repo_new(b: RepoIn, db=Depends(get_db)):
    try: i = tools.github_inspect(b.repo.strip().removeprefix("https://github.com/").strip("/"))
    except tools.ToolError as e: raise bad(str(e))
    x = db.query(SkillRepo).filter_by(repo=i["repo"]).first() or SkillRepo(repo=i["repo"]); db.add(x); x.purpose, x.stars, x.license, x.pushed_at, x.report, x.risk = b.finalidade or x.purpose or i["descricao"], i["estrelas"], i["licenca"], i["atualizado"] or "", i, i["risco"]; x.status = "rejeitado" if i["risco"] == "alto" else "avaliado"; db.commit(); return row(x)


@r.get("/skills")
def skills_list(db=Depends(get_db)):
    n = names(db); return [{**{k: v for k, v in row(x).items() if k != "content"}, "tamanho": len(x.content or ""), "revisor": (n.get(x.reviewer_id) or {}).get("nome")} for x in db.query(InstalledSkill).order_by(InstalledSkill.id.desc())]


@r.get("/skills/{sid}")
def skill_one(sid: int, db=Depends(get_db)): return row(get(db, InstalledSkill, sid))


@r.post("/skills/instalar")
def skill_install(b: RepoIn, db=Depends(get_db), u: User = Depends(owner)):
    from . import skills
    try: x = skills.install(db, b.repo, b.finalidade, u.name)
    except tools.ToolError as e: raise bad(str(e))
    except providers.NeedAI: raise
    except providers.NoProvider as e: db.rollback(); raise bad(f"A auditoria precisa de IA para revisar as skills. {e}")
    db.commit(); return row(x)


@r.post("/skills/{sid}/ativa")
def skill_toggle(sid: int, b: dict = Body(...), db=Depends(get_db), u: User = Depends(owner)):
    x = get(db, InstalledSkill, sid); x.active = bool(b.get("ativa")); log(db, u.name, "ligou_skill" if x.active else "desligou_skill", "skill", sid, x.title); db.commit(); return row(x)


@r.post("/repos/{rid}/status")
def repo_status(rid: int, b: dict = Body(...), db=Depends(get_db), u: User = Depends(owner)):
    x = get(db, SkillRepo, rid); s = b.get("status")
    if s not in ("testado", "validado", "rejeitado"): raise bad("Situação inválida.")
    if s == "testado" and not str(b.get("evidencia", "")).strip(): raise bad("Descreva o teste isolado e o resultado.")
    if s == "validado" and x.status != "testado": raise bad("Registre o teste isolado antes de validar.")
    x.status = s; x.report = {**x.report, "evidencia": b.get("evidencia", x.report.get("evidencia", ""))}; log(db, u.name, s, "repositorio", rid, b.get("evidencia", "")); db.commit(); return row(x)


# ---------- governança ----------
@r.get("/proposals")
def proposals(db=Depends(get_db)): n = names(db); return [{**row(p), "agente": n.get(p.agent_id)} for p in db.query(Proposal).order_by(Proposal.id.desc()).limit(80)]


class PropIn(BaseModel): tipo: str; titulo: str = Field(min_length=5, max_length=300); motivo: str = Field(min_length=10, max_length=4000); dados: dict = {}


@r.post("/proposals")
def proposal_new(b: PropIn, db=Depends(get_db)):
    d = b.dados; need = {"funcionario": ["unidade", "tipos", "cargo"], "departamento": ["nome", "andar"], "andar": ["nome", "andar"], "reorganizacao": ["agente", "unidade"], "substituicao": ["agente"], "capacitacao": ["agente", "habilidade"], "sistema": []}.get(b.tipo)
    if need is None or any(not d.get(k) for k in need): raise bad("Complete os dados da proposta.")
    if d.get("unidade"): get(db, Unit, d["unidade"], "Departamento")
    if d.get("agente"): get(db, Agent, int(d["agente"]), "Funcionário")
    if "andar" in d and not 1 <= int(d["andar"]) <= 30: raise bad("Andar inválido.")
    boss = db.query(Agent).filter_by(unit_slug="presidencia", is_director=True).first()
    if not autonomy.propose(db, b.tipo, b.titulo, b.motivo, autonomy.assess(db, b.motivo, "Avaliar redistribuição entre os funcionários atuais.", "Indicadores de entrega depois de 30 dias."), d, boss, f"{b.tipo}:{b.titulo}"[:120]): raise bad("Já existe uma proposta igual nos últimos 30 dias.")
    db.commit(); return {"ok": True}


@r.post("/proposals/{pid}/revert")
def proposal_revert(pid: int, db=Depends(get_db), u: User = Depends(owner)):
    p = get(db, Proposal, pid)
    try: autonomy.revert_proposal(db, p)
    except ValueError as e: raise bad(str(e))
    log(db, u.name, "reverteu", "proposta", pid); db.commit(); return row(p)


@r.get("/audit")
def audit_list(db=Depends(get_db)):
    n = names(db); return {"achados": [{**row(f), "auditor": n.get(f.agent_id)} for f in db.query(AuditFinding).order_by(AuditFinding.status, AuditFinding.id.desc()).limit(150)], "revisoes": [{**row(x), "tarefa": t, "revisor": n.get(x.reviewer_id)} for x, t in db.query(Review, Task.title).join(Task, Task.id == Review.task_id).filter(Review.kind == "auditoria").order_by(Review.id.desc()).limit(40)]}


@r.post("/audit/run")
def audit_run(db=Depends(get_db)): n = autonomy.audit(db); db.commit(); return {"novos": n}


@r.post("/audit/{fid}")
def audit_answer(fid: int, b: dict = Body(...), db=Depends(get_db), u: User = Depends(owner)):
    f = get(db, AuditFinding, fid)
    if not str(b.get("resposta", "")).strip(): raise bad("Escreva a resposta ao conselho.")
    f.response, f.status = str(b["resposta"])[:4000], "encerrado" if b.get("encerrar") else "respondido"; log(db, u.name, "respondeu", "auditoria", fid); db.commit(); return row(f)


@r.get("/reports")
def reports(db=Depends(get_db)): return [row(x, "id", "kind", "title", "client_id", "created_at") for x in db.query(Report).order_by(Report.created_at.desc()).limit(100)]


@r.get("/reports/{rid}")
def report(rid: int, db=Depends(get_db)): x = get(db, Report, rid, "Relatório"); return {**row(x), "texto": ops.report_text(x)}


class RepIn(BaseModel): tipo: str; unidade: str = ""; projeto_id: int | None = None; cliente_id: int | None = None


@r.post("/reports")
def report_new(b: RepIn, db=Depends(get_db)):
    if b.tipo not in ("diario", "departamento", "projeto", "etapa", "erros", "desempenho", "financeiro", "executivo", "cliente"): raise bad("Tipo de relatório desconhecido.")
    if b.tipo == "departamento": get(db, Unit, b.unidade, "Departamento")
    if b.tipo == "projeto": get(db, Project, b.projeto_id or 0, "Projeto")
    if b.tipo == "cliente": get(db, Client, b.cliente_id or 0, "Cliente")
    x = ops.build_report(db, b.tipo, unit=b.unidade, project_id=b.projeto_id, client_id=b.cliente_id); db.commit(); return report(x.id, db)


@r.get("/finance/summary")
def fin(db=Depends(get_db)):
    out = []; d = ops.local_today().replace(day=1)
    for _ in range(6):
        e = (d + timedelta(days=32)).replace(day=1) - timedelta(days=1); s = ops.finance_summary(db, d, e); out.append({"mes": d.isoformat()[:7], "receita": s["receita"]["real"], "despesa": s["despesa"]["real"]}); d = (d - timedelta(days=1)).replace(day=1)
    return {**ops.finance_summary(db), "meses": out[::-1], "projetos_ativos": db.query(Project).filter_by(status="ativo").count(), "concluidas_30d": db.query(Task).filter(Task.status == "concluida", Task.finished_at >= now() - timedelta(days=30)).count()}


@r.get("/notifications")
def notes(db=Depends(get_db)): return [row(n) for n in db.query(Notification).filter(Notification.client_id.is_(None)).order_by(Notification.id.desc()).limit(80)]


@r.post("/notifications/read")
def notes_read(db=Depends(get_db)): db.query(Notification).filter(Notification.client_id.is_(None)).update({"read": True}); db.commit(); return {"ok": True}


# ---------- IA e configurações ----------
def prov_row(db, p):
    ok, why, when = providers.availability(db, p); return {**row(p), "tem_chave": bool(p.key_enc), "disponivel": ok, "motivo": why, "volta_em": when.isoformat() + "Z" if when else None, "uso_24h": providers.usage_today(db, p.id)}


@r.get("/providers")
def prov_list(db=Depends(get_db)):
    d = now() - timedelta(days=7); tot = db.query(func.date(Usage.at), func.count(Usage.id), func.sum(Usage.tokens_in), func.sum(Usage.tokens_out)).filter(Usage.at >= d).group_by(func.date(Usage.at)).all()
    return {"modelos_prontos": providers.PRESETS, "provedores": [prov_row(db, p) for p in db.query(Provider).order_by(Provider.priority, Provider.id)], "consumo": [{"dia": str(a), "chamadas": b, "entrada": int(c or 0), "saida": int(e or 0)} for a, b, c, e in tot], "imagem": providers.has_image(db), "voz": media.tts_engine(), "youtube": bool(kinds.yt_key(db)), "ffmpeg": bool(__import__("shutil").which("ffmpeg"))}


class ProvIn(BaseModel):
    preset: str | None = None; name: str | None = None; base_url: str | None = None; model: str | None = None; image_model: str | None = None; chave: str | None = None; enabled: bool | None = None; free_confirmed: bool | None = None; priority: int | None = Field(None, ge=1, le=99); rpm: int | None = Field(None, ge=1, le=1000); rpd: int | None = Field(None, ge=1, le=100000)


def prov_apply(p, b):
    for k, v in b.model_dump(exclude_none=True).items():
        if k == "chave":
            if v.strip(): p.key_enc = encrypt(v.strip())
        elif k != "preset": setattr(p, k, v.strip() if isinstance(v, str) else v)
    if not p.base_url.startswith(("https://", "http://")) or "SEU_ACCOUNT_ID" in p.base_url: raise bad("Complete o endereço do provedor. No Cloudflare, troque SEU_ACCOUNT_ID pelo identificador da sua conta.")
    if not p.model: raise bad("Informe o modelo.")
    w = providers.cost_block(p)
    if w: raise bad(w)
    p.cooldown_until = None


@r.post("/providers")
def prov_new(b: ProvIn, db=Depends(get_db), u: User = Depends(owner)):
    d = providers.PRESETS.get(b.preset or "")
    if not d: raise bad("Escolha um provedor.")
    p = Provider(preset=b.preset, enabled=True, free_confirmed=False, key_enc="", priority=db.query(Provider).count() + 1, **{k: d[k] for k in ("name", "base_url", "model", "image_model", "rpm", "rpd")}); prov_apply(p, b); db.add(p); log(db, u.name, "cadastrou", "provedor", "", p.name); db.commit(); engine.unblock(db); db.commit(); return prov_row(db, p)


@r.patch("/providers/{pid}")
def prov_edit(pid: int, b: ProvIn, db=Depends(get_db), u: User = Depends(owner)): p = get(db, Provider, pid); prov_apply(p, b); log(db, u.name, "editou", "provedor", pid); db.commit(); engine.unblock(db); db.commit(); return prov_row(db, p)


@r.delete("/providers/{pid}")
def prov_del(pid: int, db=Depends(get_db), u: User = Depends(owner)): db.delete(get(db, Provider, pid)); log(db, u.name, "removeu", "provedor", pid); db.commit(); return {"ok": True}


@r.get("/providers/{pid}/models")
def prov_models(pid: int, db=Depends(get_db)):
    import httpx
    try: return providers.list_models(get(db, Provider, pid))
    except (providers.ProviderError, httpx.HTTPError) as e: raise bad(str(e) or "O provedor não respondeu.")


@r.post("/providers/{pid}/test")
def prov_test(pid: int, db=Depends(get_db)):
    """Chamada real e curta: é o único jeito de saber se o provedor funciona."""
    import httpx, time
    p = get(db, Provider, pid); w = providers.cost_block(p)
    if w: raise bad(w)
    t0 = time.time(); us = Usage(provider_id=pid, kind="teste", ok=False); db.add(us); db.commit()
    try: txt, a, b_ = providers._call_text(p, decrypt(p.key_enc), "Responda em português.", [{"role": "user", "content": "Responda apenas: funcionando"}], 400, False); p.status, p.last_error, p.cooldown_until = "ok", "", None; us.ok, us.tokens_in, us.tokens_out = True, a, b_
    except (providers.ProviderError, httpx.HTTPError) as e: p.status, p.last_error = "erro", str(e) or type(e).__name__; db.commit(); raise bad(p.last_error)
    us.ms = int((time.time() - t0) * 1000); db.commit(); engine.unblock(db); db.commit(); return {"resposta": txt[:200], "ms": us.ms}


@r.get("/settings")
def settings(db=Depends(get_db)): return {"autonomia": kinds.setting(db, "autonomia"), "politica": kinds.setting(db, "politica"), "ciclo": kinds.setting(db, "ciclo"), "youtube": bool(kinds.yt_key(db))}


@r.put("/settings")
def settings_put(b: dict = Body(...), db=Depends(get_db), u: User = Depends(owner)):
    if "autonomia" in b: db.merge(Setting(key="autonomia", value={**kinds.setting(db, "autonomia"), "ligada": bool(b["autonomia"].get("ligada"))}))
    if "politica" in b:
        p = dict(kinds.setting(db, "politica"))
        for k in ("aprovacao_final", "auditar_entregas_finais", "publicar_apos_revisao"):
            if k in b["politica"]: p[k] = bool(b["politica"][k])
        db.merge(Setting(key="politica", value=p))          # o orçamento de R$ 0,00 não é editável pela interface
    if "youtube" in b: i = dict(kinds.setting(db, "integracoes")); i["youtube_enc"] = encrypt(str(b["youtube"]).strip()); db.merge(Setting(key="integracoes", value=i))
    log(db, u.name, "editou", "configuracoes", "", ", ".join(b)); db.commit(); engine.wake.set(); return settings(db)


# ---------- sistema ----------
@r.get("/system")
def system(db=Depends(get_db)):
    sz = db.query(func.coalesce(func.sum(FileRow.size), 0)).scalar(); tbl = {t: db.query(func.count()).select_from(M).scalar() for t, M in (("tarefas", Task), ("mensagens", Message), ("memorias", Memory), ("arquivos", FileRow), ("eventos", TaskEvent))}
    return {"versao": config.VERSION, "banco": "PostgreSQL" if "postgres" in config.DATABASE_URL else "SQLite", "armazenamento": {"usado": int(sz), "limite": config.STORAGE_QUOTA}, "registros": tbl, "erros": [row(e) for e in db.query(ErrorLog).order_by(ErrorLog.status, ErrorLog.last_at.desc()).limit(40)], "operacoes": [row(o) for o in db.query(OpLog).order_by(OpLog.id.desc()).limit(80)],
            "backups": [row(b) for b in db.query(Backup).order_by(Backup.id.desc())], "endereco": config.PUBLIC_URL, "gatilho": bool(config.CRON_TOKEN), "trabalhador": config.WORKER, "ciclo": kinds.setting(db, "ciclo")}


@r.post("/system/cycle")
def system_cycle(): return autonomy.cycle(force=True)


@r.post("/system/errors/{eid}/resolve")
def err_ok(eid: int, db=Depends(get_db)): get(db, ErrorLog, eid).status = "resolvido"; db.commit(); return {"ok": True}


@r.post("/system/backup")
def backup_now(db=Depends(get_db), u: User = Depends(owner)): b = backup.make(db); log(db, u.name, "backup", "sistema", b.id); db.commit(); return row(b)


@r.get("/system/backup/full")
def backup_full(db=Depends(get_db), u: User = Depends(owner)):
    raw, n = backup.dump(db); log(db, u.name, "baixou_backup", "sistema", "", f"{n} registros"); db.commit(); return Response(raw, media_type="application/gzip", headers={"Content-Disposition": f'attachment; filename="lenix-backup-{ops.local_today()}.json.gz"'})


@r.get("/system/backup/{bid}")
def backup_get(bid: int, db=Depends(get_db)): b = get(db, Backup, bid, "Backup"); return Response(bytes(b.data_blob), media_type="application/gzip", headers={"Content-Disposition": f'attachment; filename="lenix-backup-{b.id}.json.gz"'})


@r.post("/system/restore")
async def restore(request: Request, arquivo: UploadFile = Up(...), confirmar: str = "", db=Depends(get_db), u: User = Depends(owner)):
    if request.query_params.get("confirmar") != "RESTAURAR": raise bad("Confirme digitando RESTAURAR.")
    raw = await arquivo.read(800_000_000)
    with engine._lock:
        db.commit(); db.close()
        try: return backup.restore(raw)
        except ValueError as e: raise bad(str(e))


# ---------- arquivos ----------
TYPES = {"image/png": b"\x89PNG", "image/jpeg": b"\xff\xd8", "image/webp": b"RIFF", "video/mp4": b"ftyp", "application/pdf": b"%PDF"}


async def save_upload(db, up: UploadFile, client_id):
    raw = await up.read(config.MAX_UPLOAD + 1); sig = TYPES.get(up.content_type or "")
    if not sig or sig not in raw[:16]: raise bad("Envie PNG, JPG, WebP, MP4 ou PDF.")
    try: kinds.check_quota(db, len(raw))
    except ValueError as e: raise bad(str(e), 413)
    f = FileRow(client_id=client_id, name=(up.filename or "arquivo").replace("/", "_").replace("\\", "_")[:200], mime=up.content_type, size=len(raw), data_blob=raw); db.add(f); db.flush(); return f


@r.post("/files")
async def file_up(arquivo: UploadFile = Up(...), client_id: int = 0, db=Depends(get_db)):
    if client_id: get(db, Client, client_id, "Cliente")
    f = await save_upload(db, arquivo, client_id or None); db.commit(); return row(f)


@r.get("/files")
def files(db=Depends(get_db)): return [row(f) for f in db.query(FileRow).order_by(FileRow.id.desc()).limit(200)]


@r.delete("/files/{fid}")
def file_del(fid: int, db=Depends(get_db), u: User = Depends(owner)): f = get(db, FileRow, fid, "Arquivo"); log(db, u.name, "excluiu", "arquivo", fid, f.name); db.delete(f); db.commit(); return {"ok": True}
