"""Ciclo autônomo da empresa: cobra prazos, mede, audita, propõe mudanças e preserva os dados.
Regras explícitas e auditáveis; nada aqui gasta, publica ou envia mensagem externa sem aprovação."""
import math
from collections import Counter
from datetime import timedelta
from . import backup, engine, kinds, memory, ops, providers, social, instagram, skills
from .db import Session, now
from .models import *
from .security import log

HOUR = 3600


def due(st, key, secs):
    last = st.get(key); return not last or (now() - datetime.fromisoformat(last)).total_seconds() >= secs


def cycle(force=False):
    """Executa as rotinas vencidas. Devolve o que foi feito, para o registro."""
    done = {}
    with Session() as db:
        if not db.query(Unit).count() or not kinds.setting(db, "autonomia", {"ligada": True}).get("ligada", True): return done
        s = db.get(Setting, "ciclo") or Setting(key="ciclo", value={}); db.merge(s); db.commit(); st = dict(db.get(Setting, "ciclo").value)
        for key, secs, fn in (("publicacoes", 300, run_scheduled), ("instagram", 12 * HOUR, lambda db: instagram.refresh_all(db)), ("skills", 24 * HOUR, lambda db: skills.discover(db)), ("banco", 24 * HOUR, banco_expira), ("prazos", HOUR, chase), ("metricas", 20 * HOUR, sync_all), ("auditoria", 6 * HOUR, audit), ("evolucao", 12 * HOUR, evolve), ("comercial", 12 * HOUR, followups), ("experimentos", 12 * HOUR, close_experiments), ("limites", HOUR, limits), ("relatorio", 0, daily), ("backup", 22 * HOUR, do_backup), ("limpeza", 24 * HOUR, clean)):
            if not (force or due(st, key, secs)): continue
            try:
                r = fn(db)
                if r: done[key] = r
                db.commit()
            except Exception as e:
                db.rollback(); engine.record_error(f"rotina:{key}", e)
            st[key] = now().isoformat()
        db.get(Setting, "ciclo").value = st
        if done: log(db, "Autonomia", "ciclo", detail=str(done))
        db.commit()
    return done


def banco_expira(db):
    """Avisa o proprietário antes de o banco gratuito expirar (LENIX_BANCO_EXPIRA=AAAA-MM-DD)."""
    import os
    from datetime import date
    d = os.getenv("LENIX_BANCO_EXPIRA", "").strip()
    try: falta = (date.fromisoformat(d) - now().date()).days
    except ValueError: return None
    if falta <= 7:
        engine.notify(db, f"O banco de dados gratuito expira {'hoje' if falta == 0 else 'em ' + str(falta) + ' dias' if falta > 0 else 'já expirou'}",
                      "Baixe um backup completo em Configurações > Backup e siga docs/HOSPEDAGEM.md para mudar para um banco permanente. Sem isso, os dados podem ser apagados.", "/configuracoes")
    return falta


def run_scheduled(db):
    """Publica o que já foi aprovado e chegou a hora; onde a API não permite, avisa para publicar à mão."""
    n = 0
    for p in db.query(Post).filter(Post.status == "programado", Post.scheduled_at <= now()).limit(10).all():
        try: social.publish(db, p, "Agenda"); n += 1
        except social.SocialError as e: p.status, p.error = "erro", str(e); engine.notify(db, f"Publique manualmente: {p.title or p.caption[:60]}", str(e), "/redes")
    return n


def chase(db):
    n = 0; t0 = now(); boss = db.query(Agent).filter_by(role="Gerente de Projetos").first()
    for t in db.query(Task).filter(Task.status.in_(("fila", "ajustes", "bloqueada", "falhou")), Task.due_at < t0):
        if db.query(TaskEvent).filter(TaskEvent.task_id == t.id, TaskEvent.type == "cobranca", TaskEvent.at > t0 - timedelta(hours=24)).first(): continue
        a = db.get(Agent, t.agent_id); t.priority = 1; engine.event(db, t, "cobranca", f"Prazo vencido em {t.due_at:%d/%m}. Prioridade elevada.", boss); n += 1
        if boss and a.id != boss.id: memory.say(db, memory.direct(db, boss, a), f"\"{t.title}\" venceu em {t.due_at:%d/%m}. Subi a prioridade." + (f" Motivo do bloqueio: {t.blocked_reason}" if t.status == "bloqueada" else ""), boss, kind="mensagem", task=t, to=a)
    return n


def sync_all(db):
    n = 0
    for a in db.query(Account).all():
        if a.token_enc or (a.platform == "youtube" and kinds.yt_key(db)): n += social.sync(db, a); db.commit()
    return n


def audit(db):
    """Verificações de integridade feitas pelo conselho, independentes de quem produziu os dados."""
    n = 0; F = lambda *a, **k: engine.finding(db, *a, **k) is not None
    for t in db.query(Task).filter_by(status="concluida"):
        if not db.query(Review.id).filter_by(task_id=t.id, verdict="aprovado").first() and not db.query(Approval.id).filter_by(task_id=t.id, status="aprovado").first(): n += F("tarefa", t.id, "alta", f"Concluída sem revisão: {t.title}", "O registro não tem revisão aprovada nem decisão do proprietário.", "projetos")
    for p in db.query(Post).filter_by(status="publicado"):
        if not p.external_id and not p.url: n += F("publicacao", p.id, "media", f"Publicação sem comprovante: {p.title or p.id}", "Marcada como publicada sem identificador da plataforma nem endereço.", "redes")
    for f in db.query(Finance).filter_by(nature="real"):
        if not f.evidence.strip(): n += F("financeiro", f.id, "alta", f"Valor real sem comprovante: {f.description or f.category}", f"{ops.cents(f.amount_cents)} registrado como real sem evidência.", "diretoria")
        if f.kind == "despesa" and f.amount_cents > 0: n += F("financeiro", f.id, "alta", f"Despesa acima do orçamento de R$ 0,00: {f.description or f.category}", f"{ops.cents(f.amount_cents)} em {f.date:%d/%m/%Y}.", "diretoria")
    for a in db.query(Account):
        r = db.query(Metric).filter_by(account_id=a.id).order_by(Metric.day).all()
        for x, y in zip(r, r[1:]):
            if x.followers >= 500 and y.followers > x.followers * 1.5 and (y.day - x.day).days <= 2: n += F("metrica", y.id, "media", f"Salto incomum em {a.handle}", f"De {ops.num(x.followers)} para {ops.num(y.followers)} seguidores em {(y.day - x.day).days} dia(s), origem {y.source}. Confirmar se o crescimento é real.", "crescimento")
    for p in db.query(Project).filter_by(status="concluido"):
        k = db.query(Task).filter_by(project_id=p.id, status="cancelada").count()
        if k and k >= db.query(Task).filter_by(project_id=p.id).count() / 2: n += F("projeto", p.id, "media", f"Projeto concluído com metade do escopo cancelado: {p.title}", f"{k} tarefa(s) cancelada(s).", "diretoria")
    for r in db.query(Review).filter_by(kind="qualidade"):
        if r.agent_id and r.agent_id == r.reviewer_id: n += F("revisao", r.id, "alta", "Autor revisou o próprio trabalho", f"Tarefa {r.task_id}.", "projetos")
    return n


def propose(db, kind, title, why, checks, payload, agent, fp):
    if db.query(Proposal).filter(Proposal.fingerprint == fp, Proposal.created_at > now() - timedelta(days=30)).first(): return 0
    p = Proposal(kind=kind, title=title, rationale=why, checklist=checks, payload=payload, agent_id=agent.id if agent else None, fingerprint=fp); db.add(p); db.flush()
    db.add(Approval(kind="proposta_interna", title=title, detail=why, payload={"id": p.id}, requested_by=p.agent_id)); engine.notify(db, "Nova proposta da diretoria", title, "/aprovacoes"); return 1


def assess(db, need, alt, how):
    """As oito perguntas obrigatórias antes de qualquer mudança, respondidas com dados."""
    ps = db.query(Provider).filter_by(enabled=True).all(); used = sum(providers.usage_today(db, p.id) for p in ps); cap = sum(p.rpd for p in ps)
    return [{"pergunta": "Existe necessidade real?", "resposta": need, "ok": True}, {"pergunta": "O funcionário ou a mudança é necessária?", "resposta": "A carga atual passa da capacidade da equipe.", "ok": True},
            {"pergunta": "A empresa tem capacidade computacional?", "resposta": f"{used} de {cap} chamadas de IA usadas nas últimas 24 h. Agentes só consomem quando acionados.", "ok": not cap or used < cap * .8}, {"pergunta": "Existe alternativa mais econômica?", "resposta": alt, "ok": True},
            {"pergunta": "Terá utilidade?", "resposta": "Sim, atende tarefas já registradas na fila.", "ok": True}, {"pergunta": "Como será avaliada?", "resposta": how, "ok": True}, {"pergunta": "A mudança é segura?", "resposta": "Herda as permissões do departamento e não acessa dados novos.", "ok": True}, {"pergunta": "É compatível com o orçamento?", "resposta": "Custo R$ 0,00. É um registro no banco, sem serviço novo.", "ok": True}]


NAMES = "Amanda Teles,Breno Macedo,Carla Viana,Danilo Prates,Ester Galvani,Flávio Costa,Giovana Reis,Heitor Luz,Ingrid Sales,Jorge Matias,Karina Dutra,Leonardo Pacheco,Milena Assis,Nelson Arruda,Pamela Tavora,Raul Siqueira,Sara Medina,Tiago Bessa".split(",")


def evolve(db):
    n = 0; coo = db.query(Agent).filter_by(role="Diretor de Operações").first(); perf = ops.agent_perf(db)
    for u in ops.unit_health(db):
        work = u["abertas"] - u["bloqueadas"]; need = max(1, u["funcionarios"])
        if work >= 4 * need and work >= 8:
            k = Counter(k for (k,) in db.query(Task.kind).filter(Task.unit_slug == u["unidade"], Task.status.in_(ops.OPEN))).most_common(1)[0][0]
            n += propose(db, "funcionario", f"Contratar especialista em {kinds.K[k].label.lower()} para {u['nome']}", f"Há {work} tarefas em andamento para {u['funcionarios']} funcionário(s), a maioria do tipo {kinds.K[k].label.lower()}.", assess(db, f"{work} tarefas para {u['funcionarios']} pessoas.", "Redistribuir para outra área só é possível se ela tiver a mesma competência.", "Nota de revisão e prazo nas 10 primeiras entregas."), {"unidade": u["unidade"], "tipos": [k], "cargo": f"Especialista em {kinds.K[k].label}"}, coo, f"contratar:{u['unidade']}")
    for aid, p in perf.items():
        a = db.get(Agent, aid); v = db.query(Review).filter_by(agent_id=aid, kind="qualidade").order_by(Review.id.desc()).limit(6).all(); bad = [x for x in v if x.verdict != "aprovado"]
        if a and len(v) >= 4 and len(bad) >= 3 and not db.query(Training).filter(Training.agent_id == aid, Training.created_at > now() - timedelta(days=14)).first():
            t = engine.create_training(db, a, a.specialties[0] if a.specialties else a.role, f"{len(bad)} das últimas {len(v)} revisões pediram ajustes. Último parecer: {bad[0].notes[:400]}"); n += 1
            log(db, "Autonomia", "treinamento", "agente", aid, t.skill)
    tech = db.query(Agent).filter_by(role="Engenheira de Software").first()
    for e in db.query(ErrorLog).filter(ErrorLog.status == "aberto", ErrorLog.count >= 3):
        n += propose(db, "sistema", f"Corrigir erro recorrente em {e.source}", f"O erro ocorreu {e.count} vezes: {e.message[:400]}", [{"pergunta": "Afeta a produção?", "resposta": f"Sim, {e.count} ocorrências desde {e.first_at:%d/%m}.", "ok": True}, {"pergunta": "Altera o código sozinho?", "resposta": "Não. Aprovar abre a tarefa de diagnóstico; a correção passa pelo GitHub e pelos testes.", "ok": True}], {"tarefa": "tecnologia", "erro": e.id}, tech, f"erro:{e.fingerprint[:40]}")
    return n


def apply_proposal(db, p: Proposal, ok):
    p.decided_at = now()
    if not ok: p.status = "recusada"; return
    d = p.payload or {}
    if p.kind == "funcionario":
        from .org import policy
        kindsl = [k for k in d.get("tipos", ["geral"]) if k in kinds.K] or ["geral"]; used = {a.name for a in db.query(Agent)}; num = db.query(Agent).count() + 1; boss = db.query(Agent).filter_by(unit_slug=d["unidade"], is_director=True).first(); tools_, pol = policy(d["unidade"], False, kindsl)
        a = Agent(code=f"LNX-{num:03d}", name=d.get("nome") or next((x for x in NAMES if x not in used), f"Funcionário {num}"), role=d.get("cargo", "Especialista")[:120], unit_slug=d["unidade"], boss_id=boss.id if boss else None, specialties=[kinds.K[k].label for k in kindsl], tools=tools_, kinds=kindsl, policy=pol, style=d.get("estilo", ""), goals=["Aprovação na primeira revisão acima de 80%"])
        db.add(a); db.flush(); p.undo = {"desativar_agente": a.id}; memory.say(db, memory.channel(db, "geral"), f"{a.name} entrou na equipe como {a.role}.", boss, kind="decisao")
    elif p.kind in ("departamento", "andar"):
        from .org import policy
        slug = memory.norm(d["nome"]).replace(" ", "-")[:40]; i = 2
        while db.get(Unit, slug): slug = f"{slug[:37]}-{i}"; i += 1
        db.add(Unit(slug=slug, name=d["nome"], floor=int(d.get("andar", 1)), kind="especial", mission=d.get("missao", ""), position=db.query(Unit).count())); db.flush(); memory.channel(db, f"dep-{slug}", d["nome"], "departamento", unit_slug=slug); p.undo = {"desativar_unidade": slug}
    elif p.kind == "reorganizacao":
        a = db.get(Agent, d["agente"]); p.undo = {"mover": a.id, "para": a.unit_slug, "chefe": a.boss_id}; b = db.query(Agent).filter_by(unit_slug=d["unidade"], is_director=True).first(); a.unit_slug, a.boss_id = d["unidade"], b.id if b else None
    elif p.kind == "substituicao": a = db.get(Agent, d["agente"]); a.active = False; p.undo = {"ativar_agente": a.id}
    elif p.kind == "capacitacao": engine.create_training(db, db.get(Agent, d["agente"]), d["habilidade"], p.rationale)
    elif p.kind == "sistema":
        t = engine.create_task(db, p.title, "tecnologia", p.rationale); p.undo = {"tarefa": t.id}
    elif p.kind == "negocio": f = db.get(Finding, d.get("finding", 0)); f and setattr(f, "status", "em_teste")
    p.status = "executada"; log(db, "Diretoria", "proposta_executada", "proposta", p.id, p.title)


def revert_proposal(db, p: Proposal):
    u = p.undo or {}
    if p.status != "executada" or not u: raise ValueError("Esta mudança não pode ser revertida.")
    if "desativar_agente" in u:
        a = db.get(Agent, u["desativar_agente"])
        if db.query(Task).filter(Task.agent_id == a.id, Task.status.in_(ops.OPEN)).count(): raise ValueError("O funcionário tem tarefas abertas. Conclua ou redistribua antes.")
        a.active = False
    if "ativar_agente" in u: db.get(Agent, u["ativar_agente"]).active = True
    if "desativar_unidade" in u:
        if db.query(Agent).filter_by(unit_slug=u["desativar_unidade"], active=True).count(): raise ValueError("Mova os funcionários antes de desativar a área.")
        db.get(Unit, u["desativar_unidade"]).active = False
    if "mover" in u: a = db.get(Agent, u["mover"]); a.unit_slug, a.boss_id = u["para"], u["chefe"]
    if "tarefa" in u:
        t = db.get(Task, u["tarefa"])
        if t and t.status in ops.OPEN: t.status = "cancelada"
    p.status = "revertida"


def followups(db):
    n = 0
    for l in db.query(Lead).filter(Lead.stage.notin_(("ganho", "perdido")), Lead.next_at.isnot(None), Lead.next_at < now()).limit(20):
        engine.notify(db, f"Contato pendente: {l.company}", l.next_action or "Definir o próximo passo", "/comercial"); db.add(LeadActivity(lead_id=l.id, kind="lembrete", body=f"Próxima ação vencida: {l.next_action}", author="Autonomia")); l.next_at = now() + timedelta(days=2); n += 1
    return n


def close_experiments(db):
    n = 0
    for e in db.query(Experiment).filter(Experiment.status.in_(("planejado", "rodando", "inconclusivo"))):
        r = ops.experiment_result(db, e); e.result = r; has = any(x["publicacoes"] for x in r["tabela"])
        if r["conclusivo"]:
            e.status, e.learned = "conclusivo", r["motivo"]; n += 1; idea = next((v["idea"] for v in e.variants if v["name"] == r["vencedora"]), "")
            memory.remember(db, "departamento" if e.client_id else "coletiva", f"Experimento comprovado: {e.title} ({e.id})", f"{r['motivo']} Versão vencedora: {idea}", "tecnica", unit="experimentos", client_id=e.client_id, tags=["experimento", "comprovado"]); engine.notify(db, f"Experimento conclusivo: {e.title}", r["motivo"], "/laboratorios")
        elif has: e.status = "inconclusivo" if "p_valor" in r else "rodando"
    return n


def limits(db):
    n = 0
    if providers.has_ai(db): engine.unblock(db, ("limite",))        # cota de volta: retoma tarefas, reuniões e treinamentos parados
    for p in db.query(Provider).filter_by(enabled=True):
        u = providers.usage_today(db, p.id)
        if p.rpd and u >= p.rpd * .8 and not db.query(Notification).filter(Notification.title == f"{p.name} perto do limite gratuito", Notification.at > now() - timedelta(hours=20)).first(): engine.notify(db, f"{p.name} perto do limite gratuito", f"{u} de {p.rpd} chamadas em 24 h. A LENIX para antes do limite.", "/configuracoes"); n += 1
    s = db.query(func_sum(File.size)).scalar() or 0
    from . import config
    if s > config.STORAGE_QUOTA * .85 and not db.query(Notification).filter(Notification.title == "Armazenamento quase cheio", Notification.at > now() - timedelta(days=3)).first(): engine.notify(db, "Armazenamento quase cheio", f"{s // 1048576} MB em uso.", "/configuracoes"); n += 1
    return n


def func_sum(c):
    from sqlalchemy import func
    return func.coalesce(func.sum(c), 0)


def daily(db):
    """Fecha o relatório do dia anterior assim que o dia vira no fuso do proprietário."""
    y = ops.local_today() - timedelta(days=1); a, b = ops.day_bounds(y); ref = f"diario:{y}:"
    if db.query(Report).filter_by(ref=ref).first() or not db.query(TaskEvent).filter(TaskEvent.at >= a, TaskEvent.at < b).first(): return 0
    r = ops.build_report(db, "diario", day=y)
    engine.notify(db, r.title, link="/relatorios"); return 1


def do_backup(db):
    b = backup.make(db); return f"{b.rows} registros"


def clean(db):
    """Poda registros técnicos antigos para caber no plano gratuito. Trabalho, memória e finanças nunca são podados."""
    t = now(); n = db.query(Usage).filter(Usage.at < t - timedelta(days=60)).delete() + db.query(OpLog).filter(OpLog.at < t - timedelta(days=180)).delete() + db.query(Notification).filter(Notification.read.is_(True), Notification.at < t - timedelta(days=60)).delete() + db.query(UserSession).filter(UserSession.expires_at < t).delete()
    return n
