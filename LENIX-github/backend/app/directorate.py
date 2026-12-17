"""Diretoria: interpreta ordens em linguagem natural, planeja, distribui e responde com dados."""
import re
from datetime import timedelta
from . import engine, kinds, memory, ops, providers, tools
from .db import now
from .kinds import K
from .memory import norm
from .models import *
from .providers import NoProvider

# Planos de referência usados quando não há IA: (tipo, título, depende de quais posições)
PLAYBOOKS = {
 "campanha": ("Campanha", [("pesquisa_mercado", "Pesquisar mercado e público", []), ("analise_dados", "Analisar dados da conta", []), ("posicionamento", "Definir a mensagem da campanha", [0]), ("marca", "Definir a direção visual", []), ("textos", "Escrever os textos da campanha", [2]), ("roteiro", "Escrever o roteiro do vídeo", [2]),
                           ("criativo", "Criar as peças", [3, 4]), ("video", "Renderizar o vídeo", [3, 5]), ("calendario", "Planejar as publicações", [4]), ("crescimento", "Definir metas e acompanhamento", [1])], ["Peças aprovadas", "Publicações realizadas", "Engajamento por publicação"]),
 "comercial": ("Conquista de clientes", [("prospeccao", "Encontrar empresas com potencial", []), ("oportunidades", "Escolher o nicho de ataque", []), ("posicionamento", "Definir a oferta", [1]), ("proposta", "Preparar o modelo de proposta", [2]), ("textos", "Escrever a abordagem de contato", [2])], ["Empresas qualificadas", "Contatos autorizados", "Propostas enviadas", "Clientes fechados"]),
 "concorrencia": ("Análise de concorrência", [("concorrentes", "Observar os concorrentes", []), ("palavras_chave", "Comparar temas e palavras-chave", []), ("posicionamento", "Encontrar o espaço livre", [0])], ["Concorrentes observados", "Oportunidades priorizadas"]),
 "crescimento": ("Crescimento da conta", [("analise_dados", "Medir a situação atual", []), ("viral", "Estudar formatos de alto alcance", []), ("crescimento", "Definir a estratégia por marcos", [0, 1]), ("experimento", "Desenhar um experimento de conteúdo", [2]), ("calendario", "Planejar as publicações", [2]), ("distribuicao", "Planejar a distribuição", [2])], ["Seguidores por dia", "Retenção", "Próximo marco"]),
 "video": ("Produção de vídeo", [("roteiro", "Escrever o roteiro", []), ("marca", "Definir a direção visual", []), ("video", "Renderizar o vídeo", [0, 1])], ["Vídeo verificado"]),
 "identidade": ("Identidade visual", [("posicionamento", "Definir o posicionamento", []), ("marca", "Criar logo, paleta e tipografia", []), ("criativo", "Aplicar a identidade em peças", [1])], ["Logo em vetor", "Aplicações aprovadas"]),
 "seo": ("SEO", [("seo", "Auditar o site", []), ("palavras_chave", "Mapear palavras-chave", []), ("textos", "Escrever as pautas prioritárias", [1])], ["Nota técnica", "Páginas corrigidas"]),
 "anuncios": ("Plano de anúncios", [("pesquisa_mercado", "Pesquisar o público", []), ("anuncios", "Planejar a campanha paga", [0]), ("textos", "Escrever os anúncios", [1]), ("criativo", "Criar as peças", [2])], ["Plano aprovado", "Custo por resultado"]),
 "redes": ("Conteúdo para redes", [("tendencias", "Pesquisar tendências", []), ("calendario", "Montar o calendário", [0]), ("criativo", "Criar as peças", [1])], ["Publicações aprovadas"]),
 "negocios": ("Novo negócio", [("negocios", "Avaliar a oportunidade", []), ("pesquisa_mercado", "Validar a demanda", []), ("proposta", "Esboçar a oferta", [0])], ["Evidência de demanda"]),
 "relatorio": ("Relatório", [("relatorio", "Gerar o relatório", [])], []), "diagnostico": ("Diagnóstico", [("diagnostico", "Identificar departamentos com dificuldade", [])], []), "inovacao": ("Pesquisa de ferramentas", [("inovacao", "Pesquisar ferramentas abertas", [])], ["Ferramentas avaliadas"]),
}
RULES = [("diagnostico", r"departamento.*(dificuld|problema|atras)|(dificuld|gargalo).*departamento|diagnostic"), ("relatorio", r"\brelatori|desempenho da empresa|balanco"), ("concorrencia", r"concorren"), ("identidade", r"identidade|logo\b|logotipo|marca nova|branding|paleta"),
         ("anuncios", r"anuncio|trafego pago|\bads\b|midia paga"), ("comercial", r"(novos?|conquist\w*|encontr\w*|busc\w*|consegu\w*|prospec\w*).{0,40}(clientes?|empresas?)|prospec|encontr\w* (restaurante|cafe|clinica|loja|pet)"), ("crescimento", r"crescimento|seguidor|crescer|viraliz|milhao"),
         ("campanha", r"campanha|lancamento"), ("video", r"\bvideo|comercial de|\bfilme|\breels?\b|animac"), ("seo", r"\bseo\b|google|site\b.*(melhor|audit)|audit\w* .*site|palavras?.chave"), ("redes", r"calendario|postagen|publicac|\bposts?\b|redes sociais|instagram|tiktok"),
         ("negocios", r"novo negocio|novo produto|novo servico|startup|subsidiaria"), ("inovacao", r"ferramenta|github|tecnologia nova|skill")]
QUESTION = re.compile(r"^(quais?|quant\w+|como (esta|vai|anda)|o que|quem|status|situacao|resumo|existe|ha |tem )", re.I)


def find_client(db, text, client_id=None):
    if client_id: return db.get(Client, client_id)
    n = norm(text); c = [x for x in db.query(Client) if len(x.name) > 2 and re.search(rf"\b{re.escape(norm(x.name))}\b", n)]
    return max(c, key=lambda x: len(x.name)) if c else None


def extract(text):
    """Segmento, cidade, quantidade, endereço e prazo citados no pedido."""
    p = {}; m = kinds.URL.search(text)
    if m: p["url"] = m.group(0).rstrip(".,;")
    s = tools.segment_of(text)
    if s: p["segmento"] = s
    m = re.search(r"\bem\s+((?:[A-ZÀ-Ý][\wÀ-ÿ'-]+)(?:\s+(?:d[aeo]s?\s+)?[A-ZÀ-Ý][\wÀ-ÿ'-]+)*)", text)
    if m and norm(m.group(1)) not in ("instagram", "tiktok", "youtube", "facebook", "google", "seo"): p["cidade"] = m.group(1)
    if re.search(r"horizontal|youtube", norm(text)): p["proporcao"] = "horizontal"
    return p


def order_tasks(specs):
    """Aceita só dependências de itens anteriores: impossibilita ciclos."""
    out = []
    for i, s in enumerate(specs): out.append({**s, "dep": sorted({d for d in s.get("dep", []) if isinstance(d, int) and 0 <= d < i})})
    return out


def create_project(db, title, goal, specs, client=None, origin="ceo", indicators=None, planned_by="regras", days=14, user=None):
    boss = db.query(Agent).filter_by(unit_slug="presidencia", is_director=True).first()
    p = Project(title=title[:300], goal=goal, client_id=client.id if client else None, origin=origin, indicators=indicators or [], planned_by=planned_by, due_at=now() + timedelta(days=days)); db.add(p); db.flush()
    import shutil
    if not shutil.which("ffmpeg") and any(x["tipo"] == "video" for x in specs):      # sem FFmpeg (modo página), o vídeo fica fora e o roteiro é a entrega
        keep = [i for i, x in enumerate(specs) if x["tipo"] != "video"]; pos = {o: n for n, o in enumerate(keep)}
        specs = [{**specs[i], "dep": [pos[d] for d in specs[i].get("dep", []) if d in pos]} for i in keep]
    ch = memory.channel(db, f"proj-{p.id}", p.title[:200], "projeto", project_id=p.id); specs = order_tasks(specs); made = []
    for i, s in enumerate(specs):
        made.append(engine.create_task(db, s["titulo"], s["tipo"], s.get("descricao") or goal, p, p.client_id, params=s.get("params") or {}, depends_on=[made[d].id for d in s["dep"]], criteria=s.get("criterios"), due_at=now() + timedelta(days=max(1, min(60, int(s.get("prazo_dias") or 2 + 2 * len(s["dep"]) + i // 2)))), by=boss))
    if len(made) > 1: made.append(engine.create_task(db, f"Entrega final: {title}"[:300], "consolidacao", goal, p, p.client_id, depends_on=[t.id for t in made], due_at=p.due_at, by=boss))
    names = {a.id: a.name for a in db.query(Agent)}
    memory.say(db, ch, f"Objetivo: {goal}\n\nDistribuição:\n" + "\n".join(f"- {t.title}: {names[t.agent_id]}, até {t.due_at:%d/%m}" for t in made) + (f"\n\nIndicadores: {', '.join(p.indicators)}" if p.indicators else ""), boss, kind="decisao", source="sistema")
    engine.wake.set(); return p, made


def answer_locally(db, text):
    """Respostas diretas a partir dos registros, sem IA."""
    n = norm(text)
    if re.search(r"dificuld|problema|gargalo|atras", n):
        bad = [u for u in ops.unit_health(db) if u["sinais"]]
        return "Departamentos que precisam de atenção:\n" + "\n".join(f"- **{u['nome']}** ({u['andar']}º andar): {'; '.join(u['sinais'])}" for u in bad) if bad else "Nenhum departamento tem atraso, falha, bloqueio ou nota baixa nos registros atuais."
    if re.search(r"receita|despesa|financ|dinheiro|fatur", n):
        f = ops.finance_summary(db); return f"Neste mês: receita real de {ops.cents(f['receita']['real'])}, prevista de {ops.cents(f['receita']['previsto'])} e despesa real de {ops.cents(f['despesa']['real'])}. Há {f['contratos_ativos']} contrato(s) ativo(s)."
    if re.search(r"seguidor|conta|rede", n):
        L = [f"- {a.handle} ({a.platform}): {ops.num(ops.account_stats(db, a)['seguidores'])} seguidores" for a in db.query(Account)]; return "Contas cadastradas:\n" + "\n".join(L) if L else "Nenhuma conta de rede social foi cadastrada ainda."
    if re.search(r"cliente", n):
        c = db.query(Client).all(); return (f"{len(c)} cliente(s): " + ", ".join(f"{x.name} ({x.status})" for x in c)) if c else "Ainda não há clientes cadastrados."
    return "Situação atual da empresa:\n" + "\n".join("- " + x for x in ops.snapshot(db).splitlines())


def handle_order(db, text, user, client_id=None):
    """Ponto de entrada do Centro de Comando. Devolve a mensagem de resposta e o projeto criado, se houver."""
    ch = memory.channel(db, "comando"); boss = db.query(Agent).filter_by(unit_slug="presidencia", is_director=True).first(); cl = find_client(db, text, client_id); P = extract(text)
    last = db.query(Message).filter_by(channel_id=ch.id).order_by(Message.id.desc()).first()
    if not (last and last.user_id == user.id and last.body == text and (now() - last.at).total_seconds() < 900):      # repetição após buscar a IA na página
        memory.say(db, ch, text, user=user, kind="ordem", source="humano", client_id=cl.id if cl else None); db.commit()
    note = ""
    if providers.has_ai(db):
        try:
            hist = db.query(Message).filter_by(channel_id=ch.id).order_by(Message.id.desc()).limit(9).all()[1:]
            cat = "\n".join(f"- {k}: {v.label}" for k, v in K.items() if k != "consolidacao"); snap = ops.snapshot(db); sysm = engine.persona(db, boss); db.commit()
            j, eng = providers.chat_json(sysm, f"O proprietário (CEO) escreveu:\n\"\"\"{text[:4000]}\"\"\"\n\nCONVERSA RECENTE\n" + "\n".join(f"{'CEO' if m.user_id else 'Diretoria'}: {m.body[:300]}" for m in reversed(hist)) + f"\n\nRETRATO DA EMPRESA (dados reais)\n{snap}\n\nCliente identificado: {cl.name if cl else 'nenhum'}\nDados extraídos: {P}\n\nTIPOS DE TAREFA DISPONÍVEIS\n{cat}\n\n"
                "Se for pergunta ou conversa, responda com os dados reais e não crie tarefas. Se for pedido de trabalho, crie o menor conjunto de tarefas que resolve (1 a 9). \"depende_de\" usa a posição (a partir de 0) de tarefas anteriores. Tarefa de vídeo exige uma de roteiro antes. Não crie a consolidação: ela é automática. Para prospecção, informe params segmento e cidade.\n"
                'Formato: {"resposta":"o que será feito ou a resposta, até 120 palavras","acao":"responder|projeto","titulo":"","objetivo":"","indicadores":[""],"prazo_dias":14,"tarefas":[{"titulo":"","tipo":"","descricao":"instrução completa","depende_de":[],"criterios":[""],"prazo_dias":2,"params":{}}]}', max_tokens=3500, agent_id=boss.id)
            if isinstance(j, dict) and j.get("resposta"):
                specs = [{"titulo": str(t.get("titulo") or K[t["tipo"]].label), "tipo": t["tipo"], "descricao": f"{t.get('descricao', '')}\n\nPedido do proprietário: {text}", "dep": [int(d) for d in t.get("depende_de", []) if str(d).isdigit()], "criterios": [str(x) for x in t.get("criterios", [])][:5], "prazo_dias": t.get("prazo_dias") if isinstance(t.get("prazo_dias"), int) else None,
                          "params": {**P, **{k: v for k, v in (t.get("params") or {}).items() if k in ("segmento", "cidade", "url", "tema", "tamanho", "proporcao", "busca", "quantidade", "relatorio") and isinstance(v, (str, int))}}} for t in (j.get("tarefas") or []) if isinstance(t, dict) and t.get("tipo") in K and t["tipo"] != "consolidacao"][:9]
                pr = None
                if j.get("acao") == "projeto" and specs: pr, _ = create_project(db, str(j.get("titulo") or text)[:200], str(j.get("objetivo") or text), specs, cl, "ceo", [str(x) for x in j.get("indicadores", [])][:6], "ia", int(j.get("prazo_dias") or 14) if str(j.get("prazo_dias") or 14).isdigit() else 14)
                m = memory.say(db, ch, str(j["resposta"]), boss, kind="decisao", source="ia", projeto=pr.id if pr else None, motor=eng); db.commit(); return m, pr
            note = "A IA respondeu em formato inesperado; usei o plano de referência.\n\n"
        except NoProvider as e:
            if e.code == "navegador": db.rollback(); raise
            db.rollback(); note = f"A IA está indisponível agora ({str(e)[:160]}); usei o plano de referência.\n\n"
    n = norm(text); key = next((k for k, rx in RULES if re.search(rx, n)), None)
    if QUESTION.search(n) or not key:
        body = note + answer_locally(db, text)
        if not key and not QUESTION.search(n): body = note + "Sem IA ativa, reconheço pedidos de campanha, clientes, concorrentes, crescimento, vídeo, identidade, SEO, anúncios, redes, relatório e diagnóstico. Não criei nenhuma tarefa.\n\n" + body
        m = memory.say(db, ch, body, boss, source="sistema"); db.commit(); return m, None
    name, plan, ind = PLAYBOOKS[key]; specs = [{"tipo": k, "titulo": t, "dep": d, "params": P, "descricao": text} for k, t, d in plan]
    if key in ("comercial",) and not (P.get("segmento") and P.get("cidade")): note += "Para a pesquisa de empresas sair, diga o segmento e a cidade. Exemplo: \"encontre cafeterias em Campinas\".\n\n"
    pr, made = create_project(db, f"{name}: {cl.name}" if cl else name, text, specs, cl, "ceo", ind)
    body = note + f"Abri o projeto **{pr.title}** com {len(made)} tarefa(s), usando o plano de referência."
    if not providers.has_ai(db):
        wait = [t.title for t in made if not K[t.kind].local]
        if wait: body += f"\n\n{len(wait)} tarefa(s) dependem de um provedor de IA e ficarão bloqueadas até você cadastrar um gratuito em Configurações: {', '.join(wait)}."
    m = memory.say(db, ch, body, boss, kind="decisao", source="sistema", projeto=pr.id); db.commit(); return m, pr


def decide(db, ap: Approval, approve: bool, note, user):
    """Aplica a decisão do proprietário ou do cliente."""
    if ap.status != "pendente": raise ValueError("Esta aprovação já foi decidida.")
    ap.status, ap.note, ap.decided_by, ap.decided_at = ("aprovado" if approve else "recusado"), note, user.id, now(); db.flush(); t = db.get(Task, ap.task_id) if ap.task_id else None
    if t and ap.kind in ("entrega_final", "revisao_impasse", "entrega_cliente"):
        a = db.get(Agent, t.agent_id); engine.event(db, t, "decisao_humana", f"{ap.status} por {user.name}. {note}")
        if approve:
            engine.finish(db, t)
        elif note.strip():
            db.add(Review(task_id=t.id, agent_id=a.id, kind="qualidade", verdict="ajustes", method="humano", notes=note)); t.status, t.revisions, t.next_run_at = "ajustes", t.revisions + 1, now()
        else: t.status = "cancelada"; engine.event(db, t, "cancelada", "Recusada sem pedido de ajuste")
        memory.say(db, engine.chan(db, t), f"Decisão sobre \"{t.title}\": {ap.status}. {note}", user=user, kind="decisao", source="humano", task=t)
    elif ap.kind == "publicacao":
        p = db.get(Post, ap.payload["post_id"])
        if approve: p.status = "programado" if p.scheduled_at else "aprovado"
        else: p.status, p.error = "recusado", note
    elif ap.kind == "resposta_comunidade":
        i = db.get(Interaction, ap.payload["id"]); i.status = "aprovada" if approve else "ignorada"
    elif ap.kind == "pedido_cliente" and approve:
        cl = db.get(Client, ap.client_id); key = next((k for k, rx in RULES if re.search(rx, norm(ap.payload.get("tipo", "") + " " + ap.payload["texto"]))), "redes"); nm, plan, ind = PLAYBOOKS[key]
        pr, _ = create_project(db, f"{nm}: {cl.name}", ap.payload["texto"], [{"tipo": k, "titulo": x, "dep": d, "params": extract(ap.payload["texto"]), "descricao": ap.payload["texto"]} for k, x, d in plan], cl, "cliente", ind)
        engine.notify(db, "Seu pedido foi aceito", pr.title, f"/portal/projetos/{pr.id}", cl.id)
    elif ap.kind == "pedido_cliente": engine.notify(db, "Seu pedido não foi aceito", note, "/portal", ap.client_id)
    elif ap.kind == "novo_cliente": db.get(Client, ap.client_id).status = "ativo" if approve else "encerrado"; engine.notify(db, "Sua conta foi ativada" if approve else "Cadastro não aprovado", note, "/portal", ap.client_id)
    elif ap.kind == "proposta_interna":
        from . import autonomy
        autonomy.apply_proposal(db, db.get(Proposal, ap.payload["id"]), approve)
    engine.wake.set()
