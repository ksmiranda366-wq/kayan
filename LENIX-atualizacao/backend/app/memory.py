"""Memória em três níveis e comunicação entre funcionários."""
import math, re, unicodedata
from .db import now
from .models import Agent, Channel, Memory, Message

STOP = set("a o os as um uma de da do das dos em no na nos nas e ou que com por para se ao aos à às mais como mas foi ser são é sua seu suas seus este esta isso quando muito já também só pelo pela até sem sobre entre depois cada onde ele ela nosso nossa".split())


def norm(t):
    return "".join(c for c in unicodedata.normalize("NFD", t.lower()) if unicodedata.category(c) != "Mn")


STOPN = {norm(w) for w in STOP}


def words(t):
    out = []
    for w in re.findall(r"[a-z0-9]{3,}", norm(t)):
        if w not in STOPN:
            out.append(w[:-1] if w.endswith("s") and len(w) > 4 else w)
    return out


def visible(db, agent: Agent | None, client_id=None):
    """Controle de acesso: um agente vê a própria memória, a do departamento e a coletiva.
    Conhecimento de um cliente só aparece em trabalho daquele cliente."""
    q = db.query(Memory).filter(Memory.status == "ativa")
    if agent:
        q = q.filter((Memory.scope == "coletiva") | ((Memory.scope == "departamento") & (Memory.unit_slug == agent.unit_slug)) |
                     ((Memory.scope == "individual") & (Memory.agent_id == agent.id)))
        q = q.filter((Memory.client_id.is_(None)) | (Memory.client_id == client_id)) if client_id else q.filter(Memory.client_id.is_(None))
    return q


def search(db, query, agent=None, client_id=None, limit=6, rows=None):
    """BM25 sobre título, conteúdo e etiquetas. Sem dependência externa."""
    docs = rows if rows is not None else visible(db, agent, client_id).order_by(Memory.id.desc()).limit(3000).all()
    q = set(words(query))
    if not q or not docs:
        return []
    toks = [words(f"{d.title} {d.title} {d.content} {' '.join(d.tags or [])}") for d in docs]
    avg = sum(map(len, toks)) / len(toks) or 1
    df = {w: sum(w in set(t) for t in toks) for w in q}
    scored = []
    for d, t in zip(docs, toks):
        s = 0
        for w in q:
            f = t.count(w)
            if f:
                s += math.log(1 + (len(docs) - df[w] + .5) / (df[w] + .5)) * f * 2.2 / (f + 1.2 * (.25 + .75 * len(t) / avg))
        if s > 0:
            scored.append((s, d))
    scored.sort(key=lambda x: -x[0])
    return [d for _, d in scored[:limit]]


def remember(db, scope, title, content, kind="experiencia", agent=None, unit=None, client_id=None, tags=None, task_id=None, status="ativa"):
    title = title[:300]
    old = db.query(Memory).filter_by(scope=scope, title=title, agent_id=agent.id if agent and scope == "individual" else None, client_id=client_id).first()
    if old:
        old.content, old.updated_at, old.status = content, now(), status
        return old
    m = Memory(scope=scope, title=title, content=content, kind=kind, agent_id=agent.id if agent and scope == "individual" else None,
               unit_slug=unit or (agent.unit_slug if agent else ""), client_id=client_id, tags=tags or [], task_id=task_id, status=status)
    db.add(m)
    return m


def channel(db, slug, name="", kind="projeto", **k):
    c = db.query(Channel).filter_by(slug=slug).first()
    if not c:
        c = Channel(slug=slug, name=name or slug, kind=kind, **k)
        db.add(c); db.flush()
    return c


def direct(db, a: Agent, b: Agent):
    x, y = sorted((a, b), key=lambda z: z.id)
    return channel(db, f"dm-{x.id}-{y.id}", f"{x.name} e {y.name}", "direto", members=[x.id, y.id])


def say(db, ch: Channel, body, agent=None, user=None, kind="mensagem", source="sistema", task=None, to=None, file=None, **meta):
    """`source` diz quem redigiu: 'ia' (texto do modelo), 'humano' ou 'sistema' (registro automático de um fato)."""
    m = Message(channel_id=ch.id, agent_id=agent.id if agent else None, user_id=user.id if user else None, to_agent_id=to.id if to else None,
                body=body[:20000], kind=kind, source=source, task_id=task.id if task else None, file_id=file, meta=meta)
    db.add(m)
    ch.last_at = now()
    db.flush()
    return m
