"""Cálculos sobre registros reais: métricas, projeções, experimentos, simulações, desempenho, finanças e relatórios."""
import random, statistics as st
from collections import Counter, defaultdict
from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo
from sqlalchemy import func
from . import config
from .db import now, row
from .models import *

MILESTONES = [100, 500, 1_000, 5_000, 10_000, 25_000, 50_000, 100_000, 250_000, 500_000, 1_000_000]
OPEN = ("fila", "executando", "revisao", "ajustes", "auditoria", "aprovacao", "bloqueada", "falhou")


def local_today() -> date:
    return datetime.now(ZoneInfo(config.TZ)).date()


def day_bounds(d: date):
    """Limites do dia local, em UTC sem fuso (formato do banco)."""
    z = ZoneInfo(config.TZ); u = ZoneInfo("UTC")
    f = lambda x: datetime.combine(x, time(), z).astimezone(u).replace(tzinfo=None)
    return f(d), f(d + timedelta(days=1))


def pct(a, b):
    return round(100 * a / b, 1) if b else None


def cents(v):
    return f"R$ {v / 100:,.2f}".replace(",", "#").replace(".", ",").replace("#", ".")


def num(v):
    return f"{v:,.0f}".replace(",", ".") if v is not None else "sem dados"


# ---------- contas ----------
def account_stats(db, acc: Account, days=30):
    rows = db.query(Metric).filter_by(account_id=acc.id).order_by(Metric.day).all()
    if not rows:
        return {"medicoes": 0, "seguidores": None, "crescimento_dia": None, "crescimento_periodo": None, "engajamento": None, "serie": []}
    last = rows[-1]; since = last.day - timedelta(days=days)
    cur = [r for r in rows if r.day >= since]; prev = [r for r in rows if since - timedelta(days=days) <= r.day < since]
    deltas = [(b.followers - a.followers) / max(1, (b.day - a.day).days) for a, b in zip(cur, cur[1:])]

    def eng(rs):
        inter = sum(r.likes + r.comments + r.shares for r in rs); base = sum(r.reach or r.views for r in rs)
        return round(100 * inter / base, 2) if base else None
    return {"medicoes": len(rows), "seguidores": last.followers, "ultimo_dia": last.day.isoformat(), "fonte": last.source,
            "crescimento_dia": round(deltas[-1]) if deltas else None, "media_dia": round(st.mean(deltas), 1) if deltas else None,
            "crescimento_periodo": cur[-1].followers - cur[0].followers if len(cur) > 1 else None, "periodo_dias": (cur[-1].day - cur[0].day).days,
            "engajamento": eng(cur), "engajamento_anterior": eng(prev), "visualizacoes": sum(r.views for r in cur), "conversoes": sum(r.conversions for r in cur),
            "serie": [{"dia": r.day.isoformat(), "seguidores": r.followers, "alcance": r.reach or r.views, "interacoes": r.likes + r.comments + r.shares, "fonte": r.source} for r in cur]}


def projection(db, acc: Account, target: int, runs=600, horizon=3650):
    """Estimativa por reamostragem dos ganhos diários observados. Nunca é garantia."""
    rows = db.query(Metric).filter_by(account_id=acc.id).order_by(Metric.day).all()
    d = []
    for a, b in zip(rows, rows[1:]):
        n = (b.day - a.day).days
        d += [(b.followers - a.followers) / n] * min(n, 7)
    if len(d) < 7:
        return {"ok": False, "motivo": f"São necessários pelo menos 7 dias de variação; há {len(d)}."}
    d, cur, rnd = d[-60:], rows[-1].followers, random.Random(acc.id * 7919 + len(rows))
    if cur >= target:
        return {"ok": True, "atingida": True}
    hit = []
    for _ in range(runs):
        # reamostra blocos de 7 dias: preserva a incerteza da média, que domina prazos longos
        m = st.mean(rnd.choice(d) for _ in range(min(len(d), 21)))
        hit.append((target - cur) / m if m > 0 else 1e9)
    hit.sort(); q = lambda p: hit[int(p * (runs - 1))]
    f = lambda x: None if x > horizon else (rows[-1].day + timedelta(days=int(x))).isoformat()
    return {"ok": True, "atingida": False, "otimista": f(q(.1)), "central": f(q(.5)), "conservador": f(q(.9)), "chance_em_10_anos": round(100 * sum(h <= horizon for h in hit) / runs),
            "premissa": f"Mantido o ritmo observado nos últimos {len(d)} dias (média de {num(st.mean(d))} seguidores por dia)."}


def goal_view(db, acc: Account):
    g = db.query(Goal).filter_by(account_id=acc.id).first()
    s = account_stats(db, acc); cur = s["seguidores"]
    target = g.target if g else 1_000_000
    nxt = next((m for m in MILESTONES if m > (cur or 0)), target)
    return {"conta": row(acc), "meta": row(g) if g else None, "alvo": target, "estatisticas": s, "proximo_marco": nxt, "progresso": round(100 * (cur or 0) / target, 2),
            "projecao_marco": projection(db, acc, nxt) if cur is not None else {"ok": False, "motivo": "Sem medições registradas."},
            "projecao_alvo": projection(db, acc, target) if cur is not None else {"ok": False, "motivo": "Sem medições registradas."}}


def check_milestones(db, acc: Account):
    g = db.query(Goal).filter_by(account_id=acc.id).first()
    last = db.query(Metric).filter_by(account_id=acc.id).order_by(Metric.day.desc()).first()
    if not g or not last:
        return []
    if not g.baseline: g.baseline = db.query(Metric).filter_by(account_id=acc.id).order_by(Metric.day).first().followers      # o ponto de partida não conta como conquista
    done = {m["marco"] for m in g.reached}
    new = [m for m in MILESTONES if g.baseline < m <= last.followers and m not in done]
    if new:
        g.reached = g.reached + [{"marco": m, "dia": last.day.isoformat()} for m in new]
    return new


# ---------- experimentos ----------
def experiment_result(db, e: Experiment):
    posts = db.query(Post).filter_by(experiment_id=e.id).all(); groups = {}
    for v in e.variants:
        vals = [float(p.metrics[e.metric]) for p in posts if p.variant == v["name"] and p.status == "publicado" and (p.metrics or {}).get(e.metric) is not None]
        groups[v["name"]] = vals
    table = [{"versao": k, "publicacoes": len(v), "media": round(st.mean(v), 2) if v else None, "valores": v} for k, v in groups.items()]
    ok = {k: v for k, v in groups.items() if len(v) >= 3}
    r = {"metrica": e.metric, "tabela": table, "conclusivo": False, "vencedora": None}
    if len(ok) < 2:
        r["motivo"] = "Cada versão precisa de pelo menos 3 publicações medidas para comparar."
        return r
    rank = sorted(ok, key=lambda k: -st.mean(ok[k])); a, b = ok[rank[0]], ok[rank[1]]
    diff = st.mean(a) - st.mean(b); pool, rnd, c = a + b, random.Random(e.id), 0
    for _ in range(4000):
        rnd.shuffle(pool); c += st.mean(pool[:len(a)]) - st.mean(pool[len(a):]) >= diff - 1e-12
    p = (c + 1) / 4001
    p = min(1.0, p * (len(ok) * (len(ok) - 1) / 2))     # correção por comparar várias versões
    r.update(p_valor=round(p, 4), diferenca=round(diff, 2), conclusivo=p < .05, vencedora=rank[0] if p < .05 else None)
    r["motivo"] = (f"\"{rank[0]}\" superou \"{rank[1]}\" em {diff:.2f} na média; a chance de isso ser acaso é de {p * 100:.1f}%." if p < .05 else
                   f"A diferença entre \"{rank[0]}\" e \"{rank[1]}\" pode ser acaso ({p * 100:.0f}%). São necessárias mais publicações.")
    return r


# ---------- simulador ----------
def simulate(options, days=90, runs=3000, seed=1):
    """Monte Carlo com premissas explícitas. Cada entrada é um intervalo [mínimo, provável, máximo]."""
    out = []
    for i, o in enumerate(options):
        rnd = random.Random(seed * 101 + i); res = []
        tri = lambda v: rnd.triangular(v[0], v[2], v[1]) if v[2] > v[0] else v[1]
        for _ in range(runs):
            posts = tri(o["posts_semana"]) * days / 7; views = tri(o["views_por_post"]); conv = tri(o["conversao_pct"]) / 100
            sat = 1 / (1 + max(0, tri(o["posts_semana"]) - 14) * .04)       # excesso de frequência reduz o alcance médio
            res.append((posts * views * sat * conv, posts * tri(o["horas_por_post"])))
        f = sorted(x[0] for x in res); h = sorted(x[1] for x in res); q = lambda a, p: a[int(p * (runs - 1))]
        out.append({"nome": o["nome"], "seguidores": {"p10": round(q(f, .1)), "p50": round(q(f, .5)), "p90": round(q(f, .9))}, "horas": {"p10": round(q(h, .1)), "p50": round(q(h, .5)), "p90": round(q(h, .9))},
                    "seguidores_por_hora": round(q(f, .5) / max(1, q(h, .5)), 1), "_f": [x[0] for x in res]})
    for a in out:
        a["chance_de_ser_a_melhor"] = round(100 * sum(all(a["_f"][k] >= b["_f"][k] for b in out) for k in range(runs)) / runs)
    for a in out:
        s = a["seguidores"]; spread = (s["p90"] - s["p10"]) / max(1, s["p50"])
        a["incerteza"] = "alta" if spread > 1.5 else "média" if spread > .8 else "baixa"; del a["_f"]
    best = max(out, key=lambda a: a["seguidores"]["p50"]); cheap = min(out, key=lambda a: a["horas"]["p50"]); eff = max(out, key=lambda a: a["seguidores_por_hora"])
    return {"dias": days, "rodadas": runs, "opcoes": out, "maior_resultado": best["nome"], "menos_recursos": cheap["nome"], "mais_eficiente": eff["nome"],
            "aviso": "Simulação baseada nas premissas informadas. É uma estimativa, não um resultado garantido."}


# ---------- desempenho ----------
def agent_perf(db, agent_id=None, days=30):
    """Indicadores por funcionário calculados só de tarefas, revisões e eventos. Sem registro, sem nota."""
    since = now() - timedelta(days=days); D = defaultdict(lambda: defaultdict(list))
    tq = db.query(Task).filter(Task.agent_id.isnot(None), Task.created_at >= since - timedelta(days=30)); rq = db.query(Review).filter(Review.at >= since)
    if agent_id:
        tq, rq = tq.filter(Task.agent_id == agent_id), rq.filter((Review.agent_id == agent_id) | (Review.reviewer_id == agent_id))
    for t in tq:
        x = D[t.agent_id]
        if t.status == "concluida" and t.finished_at and t.finished_at >= since:
            x["done"].append(t); x["rev"].append(t.revisions)
            if t.due_at: x["prazo"].append(t.finished_at <= t.due_at)
        elif t.status in ("falhou",): x["fail"].append(t)
        elif t.status in OPEN: x["open"].append(t)
    for r in rq:
        if r.agent_id and r.score is not None: D[r.agent_id]["score"].append(r.score)
        if r.agent_id: D[r.agent_id]["verd"].append(r.verdict == "aprovado")
        if r.reviewer_id: D[r.reviewer_id]["colab"].append(1)
    out = {}
    for a, x in D.items():
        n, fl = len(x["done"]), len(x["fail"]); sc = x["score"]; half = len(sc) // 2
        out[a] = {"dias": days, "concluidas": n, "em_aberto": len(x["open"]), "falhas": fl, "qualidade": round(st.mean(sc), 1) if sc else None, "precisao": pct(sum(x["verd"]), len(x["verd"])),
                  "no_prazo": pct(sum(x["prazo"]), len(x["prazo"])), "confiabilidade": pct(n, n + fl), "retrabalho": round(st.mean(x["rev"]), 2) if x["rev"] else None,
                  "revisoes_feitas": len(x["colab"]), "evolucao": round(st.mean(sc[half:]) - st.mean(sc[:half]), 1) if len(sc) >= 6 else None}
    return out if not agent_id else out.get(agent_id, {"dias": days, "concluidas": 0, "em_aberto": 0, "falhas": 0, "qualidade": None, "precisao": None, "no_prazo": None, "confiabilidade": None, "retrabalho": None, "revisoes_feitas": 0, "evolucao": None})


def unit_health(db):
    """Dificuldades reais por departamento, com o motivo de cada sinal."""
    out, t0 = [], now(); units = db.query(Unit).filter_by(active=True).order_by(Unit.position).all()
    tasks = db.query(Task).filter(Task.status.in_(OPEN)).all(); done = Counter(u for (u,) in db.query(Task.unit_slug).filter(Task.status == "concluida", Task.finished_at >= t0 - timedelta(days=7)))
    staff = Counter(u for (u,) in db.query(Agent.unit_slug).filter_by(active=True)); rev = defaultdict(list)
    for u, s in db.query(Task.unit_slug, Review.score).join(Review, Review.task_id == Task.id).filter(Review.at >= t0 - timedelta(days=30), Review.score.isnot(None)):
        rev[u].append(s)
    for u in units:
        mine = [t for t in tasks if t.unit_slug == u.slug]; blk = [t for t in mine if t.status == "bloqueada"]; late = [t for t in mine if t.due_at and t.due_at < t0]; fail = [t for t in mine if t.status == "falhou"]; sig = []
        if fail: sig.append(f"{len(fail)} tarefa(s) com falha")
        if late: sig.append(f"{len(late)} atrasada(s)")
        if blk: sig.append(f"{len(blk)} bloqueada(s): {blk[0].blocked_reason[:140]}")
        if len(mine) > 3 * max(1, staff[u.slug]): sig.append(f"{len(mine)} tarefas para {staff[u.slug]} funcionário(s)")
        if rev[u.slug] and st.mean(rev[u.slug]) < 6: sig.append(f"Nota média {st.mean(rev[u.slug]):.1f} nas revisões")
        out.append({"unidade": u.slug, "nome": u.name, "andar": u.floor, "tipo": u.kind, "funcionarios": staff[u.slug], "abertas": len(mine), "bloqueadas": len(blk), "atrasadas": len(late), "falhas": len(fail), "concluidas_7d": done[u.slug],
                    "nota": round(st.mean(rev[u.slug]), 1) if rev[u.slug] else None, "sinais": sig, "situacao": "critica" if fail or len(late) > 2 else "atencao" if sig else "normal"})
    return out


# ---------- finanças ----------
def finance_summary(db, start: date | None = None, end: date | None = None):
    end = end or local_today(); start = start or end.replace(day=1)
    q = db.query(Finance).filter(Finance.date >= start, Finance.date <= end); t = defaultdict(int)
    for f in q: t[(f.kind, f.nature)] += f.amount_cents
    active = db.query(Contract).filter_by(status="ativo").all()
    g = lambda k, n: t[(k, n)]
    return {"inicio": start.isoformat(), "fim": end.isoformat(), "receita": {n: g("receita", n) for n in ("real", "previsto", "estimado")}, "despesa": {n: g("despesa", n) for n in ("real", "previsto", "estimado")},
            "resultado_real": g("receita", "real") - g("despesa", "real"), "contratos_ativos": len(active), "recorrente_contratado": sum(c.monthly_cents for c in active), "clientes_ativos": db.query(Client).filter_by(status="ativo").count(),
            "funil": sum(v or 0 for (v,) in db.query(Lead.value_cents).filter(Lead.stage.notin_(("ganho", "perdido")))), "orcamento_autorizado": 0}


# ---------- relatórios ----------
def _names(db):
    return {a.id: a.name for a in db.query(Agent)}


def build_report(db, kind, start=None, end=None, unit="", project_id=None, client_id=None, day=None):
    """Monta um relatório apenas com registros do banco. Campos vazios aparecem vazios."""
    today = day or local_today(); a, b = day_bounds(today)
    start, end = start or (a if kind == "diario" else now() - timedelta(days=30)), end or (b if kind == "diario" else now())
    names = _names(db); q = db.query(Task)
    if unit: q = q.filter(Task.unit_slug == unit)
    if project_id: q = q.filter(Task.project_id == project_id)
    if client_id: q = q.filter(Task.client_id == client_id)
    ts = q.all(); done = [t for t in ts if t.status == "concluida" and t.finished_at and (project_id or start <= t.finished_at < end)]
    opn = [t for t in ts if t.status in OPEN]; ids = [t.id for t in ts]
    revs = [r for r in db.query(Review).filter(Review.at >= start, Review.at < end) if r.task_id in set(ids)]
    errs = db.query(ErrorLog).filter(ErrorLog.last_at >= start, ErrorLog.status == "aberto").all() if not client_id else []
    blk = [t for t in opn if t.status in ("bloqueada", "falhou")]; T = lambda t: {"id": t.id, "titulo": t.title, "quem": names.get(t.agent_id, ""), "motor": t.engine, "status": t.status}
    who = Counter(names.get(t.agent_id, "") for t in done); rej = [r for r in revs if r.verdict != "aprovado"]; sc = [r.score for r in revs if r.score is not None]
    better = []
    if blk: better.append("Desbloquear " + ", ".join(sorted({t.blocked_reason.split(".")[0] for t in blk if t.blocked_reason})[:3]) if any(t.blocked_reason for t in blk) else f"Resolver {len(blk)} tarefa(s) parada(s)")
    if len(rej) > max(1, len(revs) / 3): better.append(f"Reduzir retrabalho: {len(rej)} de {len(revs)} revisões pediram ajustes")
    if any(t.due_at and t.due_at < now() for t in opn): better.append("Repriorizar tarefas atrasadas")
    body = {"periodo": {"inicio": start.isoformat() + "Z", "fim": end.isoformat() + "Z"}, "feito": [T(t) for t in done], "quem": [{"nome": k, "entregas": v} for k, v in who.most_common()],
            "funcionou": [{"tarefa": t.title, "nota": next((r.score for r in revs if r.task_id == t.id and r.verdict == "aprovado"), None)} for t in done if t.revisions == 0][:20],
            "nao_funcionou": [{"tarefa": next((t.title for t in ts if t.id == r.task_id), ""), "motivo": r.notes[:300]} for r in rej][:20], "pendente": [T(t) for t in opn],
            "problemas": [{"titulo": t.title, "motivo": t.blocked_reason} for t in blk] + [{"titulo": f"Erro em {e.source}", "motivo": f"{e.message[:200]} ({e.count}x)"} for e in errs], "melhorar": better,
            "resultados": {"tarefas_concluidas": len(done), "revisoes": len(revs), "nota_media": round(st.mean(sc), 1) if sc else None, "aprovadas_de_primeira": pct(sum(t.revisions == 0 for t in done), len(done))}}
    if kind in ("executivo", "financeiro", "diario") and not client_id: body["financeiro"] = finance_summary(db)
    if kind in ("executivo", "desempenho") and not client_id:
        body["departamentos"] = unit_health(db); body["funcionarios"] = sorted(({"nome": names.get(i, ""), **p} for i, p in agent_perf(db).items()), key=lambda x: -x["concluidas"])
    if kind == "etapa": body["etapas"] = [{"etapa": k, "tarefas": v} for k, v in Counter(t.status for t in ts).items()]
    if kind in ("executivo", "diario", "cliente"):
        q = db.query(Account); q = q.filter_by(client_id=client_id) if client_id else q; body["contas"] = []
        for c in q:
            s = account_stats(db, c); s.pop("serie"); body["contas"].append({"conta": c.handle, "plataforma": c.platform, "status": c.status, **s})
        if not client_id:
            body["comercial"] = dict(Counter(s for (s,) in db.query(Lead.stage)))
            body["ia"] = {"chamadas": db.query(func.count(Usage.id)).filter(Usage.at >= start, Usage.at < end).scalar(), "falhas": db.query(func.count(Usage.id)).filter(Usage.at >= start, Usage.at < end, Usage.ok.is_(False)).scalar()}
    title = {"diario": f"Relatório diário de {today:%d/%m/%Y}", "departamento": f"Departamento: {getattr(db.get(Unit, unit), 'name', '')}", "projeto": f"Projeto: {getattr(db.get(Project, project_id), 'title', '') if project_id else ''}", "etapa": "Tarefas por etapa",
             "erros": "Erros e bloqueios", "desempenho": "Desempenho dos funcionários", "financeiro": "Financeiro", "executivo": "Relatório executivo", "cliente": f"Resultados: {getattr(db.get(Client, client_id), 'name', '') if client_id else ''}"}[kind]
    r = Report(kind=kind, title=title, ref=f"{kind}:{today}:{unit}{project_id or ''}{client_id or ''}", client_id=client_id, body=body)
    old = db.query(Report).filter_by(ref=r.ref).first()
    if old: old.body, old.created_at, r = body, now(), old
    else: db.add(r)
    db.flush()
    return r


def report_text(r: Report) -> str:
    b, R = r.body, r.body["resultados"]; L = [f"## {r.title}", "", f"**Resultados:** {R['tarefas_concluidas']} tarefa(s) concluída(s), {R['revisoes']} revisão(ões), nota média {R['nota_media'] if R['nota_media'] is not None else 'sem dados'}."]
    def sec(t, items, f):
        L.extend(["", f"### {t}"] + ([f"- {f(x)}" for x in items] or ["- Nada registrado no período."]))
    sec("O que foi feito e por quem", b["feito"][:15], lambda x: f"{x['titulo']} ({x['quem'] or 'sem responsável'})")
    sec("O que funcionou", b["funcionou"][:8], lambda x: f"{x['tarefa']}: aprovada sem retrabalho" + (f", nota {x['nota']}" if x["nota"] is not None else ""))
    sec("O que não funcionou", b["nao_funcionou"][:8], lambda x: f"{x['tarefa']}: {x['motivo']}")
    sec("Pendências", b["pendente"][:15], lambda x: f"{x['titulo']} ({x['status']})")
    sec("Problemas", b["problemas"][:10], lambda x: f"{x['titulo']}: {x['motivo']}")
    sec("O que precisa melhorar", b["melhorar"], str)
    if b.get("contas"): sec("Contas", b["contas"], lambda c: f"{c['conta']} ({c['plataforma']}): {num(c['seguidores'])} seguidores" + (f", média de {c['media_dia']} por dia" if c.get("media_dia") is not None else ""))
    return "\n".join(L)


def snapshot(db):
    """Retrato curto da empresa para o contexto da diretoria."""
    ts = Counter(s for (s,) in db.query(Task.status)); h = [u for u in unit_health(db) if u["sinais"]]; f = finance_summary(db)
    return "\n".join([f"Tarefas por situação: {dict(ts) or 'nenhuma'}", f"Projetos ativos: {db.query(Project).filter_by(status='ativo').count()}",
        "Clientes: " + (", ".join(f"{c.name} ({c.status}, {c.segment or 'segmento não informado'})" for c in db.query(Client).limit(20)) or "nenhum"),
        "Departamentos com sinais: " + ("; ".join(f"{u['nome']}: {', '.join(u['sinais'])}" for u in h[:8]) or "nenhum"),
        f"Potenciais clientes: {dict(Counter(s for (s,) in db.query(Lead.stage))) or 'nenhum'}", f"Mês: receita real {cents(f['receita']['real'])}, despesa real {cents(f['despesa']['real'])}. Orçamento autorizado: R$ 0,00.",
        "Aprovações pendentes do proprietário: " + str(db.query(Approval).filter_by(status="pendente", audience="owner").count())])
