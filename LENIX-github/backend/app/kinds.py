"""Tipos de tarefa: que dados cada um coleta, o que pede à IA, o que grava e o que consegue fazer sem IA."""
import json, re
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from types import SimpleNamespace as NS
from . import config, media, ops, providers, tools
from .db import now
from .memory import norm, remember
from .models import *


@dataclass
class Ctx:
    db: object
    task: Task
    agent: Agent
    client: Client | None
    brand: Brand | None
    deps: list
    facts: list = field(default_factory=list)      # texto factual coletado por ferramentas
    sources: list = field(default_factory=list)
    data: dict = field(default_factory=dict)
    files: list = field(default_factory=list)
    used: list = field(default_factory=list)

    def use(self, tool, fn, *a, **k):
        """Passa pela governança: o agente só usa ferramentas do próprio cargo."""
        if tool not in (self.agent.tools or []):
            raise PermissionError(f"{self.agent.name} não tem permissão para a ferramenta \"{tool}\".")
        try:
            r = fn(*a, **k); self.used.append({"ferramenta": tool, "ok": True}); return r
        except tools.ToolError as e:
            self.used.append({"ferramenta": tool, "ok": False, "erro": str(e)}); self.facts.append(f"[Ferramenta {tool} indisponível: {e}]"); return None

    def save(self, name, mime, data):
        f = File(client_id=self.task.client_id, project_id=self.task.project_id, task_id=self.task.id, agent_id=self.agent.id, name=name, mime=mime, size=len(data), data_blob=data)
        check_quota(self.db, len(data)); self.db.add(f); self.db.flush(); self.files.append(f); return f

    @property
    def colors(self):
        for d in self.deps:         # paleta criada pela equipe de marca no mesmo projeto tem prioridade
            if d.params.get("paleta"): return d.params["paleta"]
        base = next((c for c in (self.brand.colors if self.brand else []) if media.is_hex(c)), None)
        return media.palette(self.name, self.client.segment if self.client else "", base)

    @property
    def name(self):
        return self.client.name if self.client else self.task.params.get("marca") or "LENIX"


def check_quota(db, size):
    from sqlalchemy import func
    from . import config
    if size > config.MAX_UPLOAD: raise ValueError(f"Arquivo maior que {config.MAX_UPLOAD // 1048576} MB.")
    if (db.query(func.coalesce(func.sum(File.size), 0)).scalar() or 0) + size > config.STORAGE_QUOTA:
        raise ValueError("O armazenamento gratuito reservado para arquivos está cheio. Baixe e exclua arquivos antigos.")


def setting(db, key, default=None):
    s = db.get(Setting, key); return s.value if s else (default if default is not None else {})


def yt_key(db):
    from .security import decrypt
    return decrypt(setting(db, "integracoes").get("youtube_enc", ""))


URL = re.compile(r"https?://[^\s)>\"]+|\b(?:www\.)[^\s)>\"]+")
def url_of(c):
    m = URL.search(c.task.brief or ""); return c.task.params.get("url") or (m.group(0).rstrip(".,;") if m else "") or (c.client.website if c.client else "")


# ================= coleta de fatos =================
def topic(c):
    t = c.task.params.get("tema") or " ".join(x for x in (c.client.segment if c.client else "", ) if x) or c.task.title
    return t[:120]


def g_news(c, extra=""):
    r = c.use("noticias", tools.news, f"{topic(c)} {extra}".strip(), 10) if "noticias" in c.agent.tools else None
    if r:
        c.data["noticias"] = r; c.facts.append("Notícias recentes:\n" + "\n".join(f"- {x['titulo']} ({x['fonte']}, {x['data'][:16]})" for x in r)); c.sources += [{"titulo": x["titulo"], "url": x["url"]} for x in r[:6]]


def g_wiki(c):
    if "enciclopedia" not in c.agent.tools: return
    r = c.use("enciclopedia", tools.wiki, topic(c), 2)
    if r: c.facts.append("Enciclopédia:\n" + "\n".join(f"- {x['titulo']}: {x['resumo'][:500]}" for x in r)); c.sources += [{"titulo": x["titulo"], "url": x["url"]} for x in r]


def g_site(c):
    u = url_of(c)
    if u and "ler_site" in c.agent.tools:
        s = c.use("ler_site", tools.read_site, u)
        if s:
            c.data["site"] = s; c.sources.append({"titulo": s["titulo"] or u, "url": s["url"]})
            c.facts.append(f"Site {s['url']}:\nTítulo: {s['titulo']}\nDescrição: {s['descricao']}\nTítulos: {' | '.join(h for _, h in s['titulos'][:15])}\nTrecho: {s['texto'][:2500]}")


def accounts(c):
    q = c.db.query(Account); return (q.filter_by(client_id=c.client.id) if c.client else q).all()


def g_metrics(c):
    L, A = [], []
    for a in accounts(c):
        g = ops.goal_view(c.db, a); s = g["estatisticas"]; A.append((a, g))
        L.append(f"- {a.handle} ({a.platform}, {a.status}): {ops.num(s['seguidores'])} seguidores; média de {s.get('media_dia') if s.get('media_dia') is not None else 'sem dados'} por dia; engajamento {s['engajamento'] if s['engajamento'] is not None else 'sem dados'}%; {s['medicoes']} medição(ões); próximo marco {ops.num(g['proximo_marco'])}")
    c.data["contas"] = A
    c.facts.append("Contas e métricas registradas:\n" + ("\n".join(L) or "- Nenhuma conta com medições."))


def g_seo(c):
    u = url_of(c)
    if not u: c.facts.append("[Nenhum site informado]"); return
    r = c.use("auditoria_seo", tools.seo_audit, u)
    if r:
        c.data["seo"] = r; c.sources.append({"titulo": r["pagina"]["titulo"] or u, "url": r["url"]})
        c.facts.append(f"Auditoria de {r['url']} (nota {r['nota']}/100):\n" + "\n".join(f"- {'OK' if i['ok'] else 'FALHA'} {i['nome']}: {i['medido']}" for i in r["itens"]))


def g_terms(c):
    g_site(c); s = c.data.get("site")
    if s:
        c.data["termos"] = tools.key_terms(" ".join(h for _, h in s["titulos"]) + " " + s["texto"])
        c.facts.append("Termos mais usados no site: " + ", ".join(f"{k} ({v})" for k, v in c.data["termos"]))


def g_competitors(c):
    q = c.db.query(Competitor); cs = q.filter_by(client_id=c.client.id).all() if c.client else []; res = []; key = yt_key(c.db)
    cs = [NS(name=x.name, url=x.url, youtube=x.youtube, row=x) for x in cs]
    u = c.task.params.get("url")
    if u and not any(u in (x.url or "") for x in cs): cs.append(NS(name=u, url=u, youtube="", row=None))
    for x in cs[:6]:
        o = {"nome": x.name}
        if x.url:
            s = c.use("ler_site", tools.read_site, x.url)
            if s:
                o.update(url=s["url"], titulo=s["titulo"], descricao=s["descricao"], titulos=[h for _, h in s["titulos"][:8]], palavras=len(s["texto"].split()), termos=[k for k, _ in tools.key_terms(s["texto"], 8)]); c.sources.append({"titulo": x.name, "url": s["url"]})
        if x.youtube and key:
            y = c.use("youtube_publico", tools.yt_channel, key, x.youtube)
            if y:
                v = c.use("youtube_publico", tools.yt_videos, key, None, y["uploads"], 12) or []
                o["youtube"] = {"seguidores": y["seguidores"], "videos": y["videos"], "media_views_recentes": round(sum(i["views"] for i in v) / len(v)) if v else None, "melhor_recente": max(v, key=lambda i: i["views"]) if v else None}; c.sources.append({"titulo": y["nome"], "url": f"https://www.youtube.com/channel/{y['id']}"})
        if x.row is not None and len(o) > 1: x.row.observed, x.row.observed_at = o, now()
        if len(o) > 1: res.append(o)
    c.data["concorrentes"] = res
    c.facts.append("Concorrentes observados:\n" + ("\n".join("- " + json.dumps(o, ensure_ascii=False)[:900] for o in res) or "- Nenhum concorrente com endereço público cadastrado."))


def g_business(c):
    seg, city = c.task.params.get("segmento") or (c.client.segment if c.client else ""), c.task.params.get("cidade", "")
    if not (seg and city): c.facts.append("[Informe segmento e cidade para pesquisar empresas]"); return
    r = c.use("buscar_empresas", tools.businesses, seg, city, int(c.task.params.get("quantidade", 20)))
    if r is not None:
        c.data["empresas"] = r; c.facts.append(f"Empresas no OpenStreetMap ({seg}, {city}):\n" + "\n".join(f"- {x['empresa']} | {x['telefone'] or 'sem telefone'} | {x['site'] or 'sem site'} | {x['instagram'] or 'sem Instagram'}" for x in r)); c.sources.append({"titulo": "OpenStreetMap (© colaboradores, ODbL)", "url": "https://www.openstreetmap.org/copyright"})


def g_videos(c):
    key = yt_key(c.db)
    if key and "youtube_publico" in c.agent.tools:
        r = c.use("youtube_publico", tools.yt_videos, key, None, "", 25, True)
        if r: c.data["videos"] = r; c.facts.append("Vídeos em alta no Brasil (YouTube):\n" + "\n".join(f"- {v['titulo']} | {v['canal']} | {v['views']} views | {v['segundos']}s" for v in r)); c.sources += [{"titulo": v["titulo"], "url": v["url"]} for v in r[:5]]


def g_errors(c):
    e = c.db.query(ErrorLog).filter_by(status="aberto").order_by(ErrorLog.last_at.desc()).limit(8).all(); c.data["erros"] = e
    c.facts.append("Erros registrados no sistema:\n" + ("\n".join(f"- [{x.count}x] {x.source}: {x.message[:300]}\n{x.trace[-700:]}" for x in e) or "- Nenhum erro aberto."))


def g_github(c):
    q = c.task.params.get("busca") or c.task.title
    r = c.use("github", tools.github_search, q, 8)
    if r: c.data["repos"] = r; c.facts.append("Projetos no GitHub:\n" + "\n".join(f"- {x['repo']} ({x['estrelas']} estrelas, {x['licenca']}): {x['descricao']}" for x in r)); c.sources += [{"titulo": x["repo"], "url": x["url"]} for x in r]


def g_inter(c):
    ids = [a.id for a in accounts(c)]; r = c.db.query(Interaction).filter(Interaction.account_id.in_(ids), Interaction.status == "pendente").limit(25).all() if ids else []
    for i in r: i.category = i.category or tools.classify(i.text)
    c.data["inter"] = r; c.facts.append("Comentários e mensagens pendentes:\n" + ("\n".join(f"- id {i.id} [{i.category}] {i.author}: {i.text[:300]}" for i in r) or "- Nenhum pendente."))


def g_report(c):
    c.facts.append("Retrato da empresa:\n" + ops.snapshot(c.db))


def g_ads(c):
    q = c.db.query(AdCampaign); cs = (q.filter_by(client_id=c.client.id) if c.client else q).all(); c.data["ads"] = cs
    c.facts.append("Campanhas registradas:\n" + ("\n".join(f"- {a.name} ({a.platform}): {a.impressions} impressões, {a.clicks} cliques, {a.conversions} conversões, gasto informado {ops.cents(a.spend_cents)}, receita {ops.cents(a.revenue_cents)}" for a in cs) or "- Nenhuma."))


def g_retention(c):
    L = []
    for x in ([c.client] if c.client else c.db.query(Client).filter_by(status="ativo")):
        last = c.db.query(Project).filter_by(client_id=x.id).order_by(Project.id.desc()).first(); late = c.db.query(Task).filter(Task.client_id == x.id, Task.status.in_(ops.OPEN), Task.due_at < now()).count(); sg = []
        if not last: sg.append("nenhum projeto iniciado")
        elif (now() - last.created_at).days > 30: sg.append(f"{(now() - last.created_at).days} dias sem novo projeto")
        if late: sg.append(f"{late} entrega(s) atrasada(s)")
        for a in c.db.query(Account).filter_by(client_id=x.id):
            s = ops.account_stats(c.db, a)
            if s.get("media_dia") is not None and s["media_dia"] < 0: sg.append(f"{a.handle} perdendo seguidores")
        L.append((x, sg))
    c.data["retencao"] = L; c.facts.append("Sinais por cliente:\n" + "\n".join(f"- {x.name}: {', '.join(s) or 'sem sinal de risco'}" for x, s in L))


def g_exp(c):
    L = [(e, ops.experiment_result(c.db, e)) for e in c.db.query(Experiment).filter(Experiment.client_id == (c.client.id if c.client else None))]; c.data["exp"] = L
    c.facts.append("Experimentos:\n" + ("\n".join(f"- {e.title}: {r['motivo']}" for e, r in L) or "- Nenhum."))


# ================= execução local (sem IA) =================
def l_metrics(c):
    A = c.data["contas"]
    if not A: raise Missing("Não há contas com medições. Cadastre uma conta em Redes sociais e registre ou importe as métricas.")
    L = ["## Desempenho das contas"]
    for a, g in A:
        s = g["estatisticas"]; L += ["", f"### {a.handle} ({a.platform})"]
        if not s["medicoes"]: L.append("Sem medições. Conecte a conta ou registre os números."); continue
        L += [f"- **{ops.num(s['seguidores'])} seguidores** em {s['ultimo_dia']} (origem: {s['fonte']})", f"- Variação no período: {ops.num(s['crescimento_periodo'])} em {s['periodo_dias']} dias; média de {s['media_dia'] if s['media_dia'] is not None else 'sem dados'} por dia",
              f"- Engajamento: {s['engajamento'] if s['engajamento'] is not None else 'sem dados'}%" + (f" (antes: {s['engajamento_anterior']}%)" if s["engajamento_anterior"] is not None else "")]
        p = g["projecao_marco"]; L.append(f"- Próximo marco: {ops.num(g['proximo_marco'])}. " + (f"Estimativa: entre {p['otimista'] or 'data distante'} e {p['conservador'] or 'mais de 10 anos'}. {p['premissa']}" if p.get("ok") and not p.get("atingida") else p.get("motivo", "")))
    return "\n".join(L)


def l_growth(c):
    t = l_metrics(c); L = [t, "", "## O que os números pedem agora"]
    for a, g in c.data["contas"]:
        s = g["estatisticas"]
        if not s["medicoes"]: continue
        if s["medicoes"] < 7: L.append(f"- {a.handle}: medir todos os dias por uma semana antes de mudar a estratégia.")
        elif (s["media_dia"] or 0) <= 0: L.append(f"- {a.handle}: crescimento parado. Priorizar um experimento de formato com 3 publicações por versão.")
        else: L.append(f"- {a.handle}: ritmo positivo. Faltam {ops.num(g['proximo_marco'] - s['seguidores'])} seguidores para o próximo marco.")
    L += ["", f"A meta de 1.000.000 de seguidores por conta orienta o trabalho, mas não é uma promessa de resultado."]
    return "\n".join(L)


def l_report(c):
    k = c.task.params.get("relatorio", "executivo"); r = ops.build_report(c.db, "cliente" if c.client else k, client_id=c.client.id if c.client else None); return ops.report_text(r)


def l_health(c):
    h = ops.unit_health(c.db); bad = [u for u in h if u["sinais"]]; L = ["## Departamentos com dificuldade", ""]
    L += [f"- **{u['nome']}** ({u['andar']}º andar): {'; '.join(u['sinais'])}" for u in bad] or ["Nenhum departamento apresenta atraso, falha, bloqueio ou nota baixa nos registros atuais."]
    L += ["", f"Foram avaliadas {len(h)} áreas pelos registros de tarefas, revisões e prazos."]
    return "\n".join(L)


def l_brand(c):
    col = c.colors; lg = media.logo_svg(c.name, col, int(c.task.params.get("variacao", 0))); c.task.params = {**c.task.params, "paleta": col}
    c.save(f"Logo {c.name}.svg", "image/svg+xml", lg["completo"].encode()); c.save(f"Símbolo {c.name}.svg", "image/svg+xml", lg["simbolo"].encode())
    c.save(f"Aplicação {c.name}.png", "image/png", media.creative(c.name, (c.brand.positioning if c.brand else "")[:120], "", col, "", (1080, 1080)))
    return "\n".join([f"## Identidade visual: {c.name}", "", "### Paleta"] + [f"- **{x['nome']}** {x['hex']}: {x['uso']} (contraste {x['contraste_no_claro']}:1 sobre o claro)" for x in col] +
                     ["", "### Tipografia", "- Títulos: Saira semiexpandida, peso 650", "- Textos: Onest, peso 500", "- As duas têm licença aberta (OFL) e podem ser usadas sem custo.", "", "### Arquivos", "Logo completo e símbolo em SVG, com letras convertidas em curvas, e uma aplicação em PNG.", "",
                      "### Regras de uso", "- Manter em volta do logo uma margem igual à metade do símbolo.", "- Não usar a cor de destaque em textos pequenos quando o contraste for menor que 4,5:1."])


def deps_json(c, key):
    for d in c.deps:
        if d.params.get(key): return d.params[key]
    return c.task.params.get(key)


def l_creative(c):
    ps = deps_json(c, "pecas")
    if not ps:
        t = c.task.params.get("titulo")
        if not t: raise Missing("Para criar a peça sem IA, informe o título. Com um provedor de IA ativo, a equipe escreve o texto.", "sem_ia")
        ps = [{"titulo": t, "texto": c.task.params.get("texto", ""), "chamada": c.task.params.get("chamada", "")}]
    return make_creatives(c, ps)


SIZES = {"feed": (1080, 1350), "quadrado": (1080, 1080), "story": (1080, 1920), "thumbnail": (1280, 720)}


def make_creatives(c, ps):
    size = SIZES.get(c.task.params.get("tamanho", "feed"), SIZES["feed"]); L = [f"## Peças visuais: {c.name}", ""]
    for i, p in enumerate(ps[:5]):
        ph, how = None, "composição gráfica própria"
        if p.get("imagem") and providers.has_image(c.db):
            try:
                c.db.commit(); ph, eng = providers.image(p["imagem"], c.agent.id, c.task.id); how = f"imagem de {eng}"
            except providers.NoProvider as e: how += f" (imagem por IA indisponível: {e})"
        f = c.save(f"Peça {i + 1} {c.name}.png", "image/png", media.creative(p.get("titulo", ""), p.get("texto", ""), p.get("chamada", ""), c.colors, c.name, size, ph, i)); L += [f"{i + 1}. **{media.clean(p.get('titulo', ''))}** - {p.get('texto', '')} ({size[0]}x{size[1]}, {how})"]
    return "\n".join(L)


def l_video(c):
    sc = deps_json(c, "cenas")
    if not sc: raise Missing("Falta um roteiro com cenas. Crie antes uma tarefa de roteiro ou informe as cenas.", "dependencia")
    import shutil
    if not shutil.which("ffmpeg"): raise Missing("A montagem de vídeo precisa do FFmpeg, que existe na versão instalada e na hospedada, mas não no modo página do Claude. O roteiro e as peças continuam disponíveis aqui.", "dado")
    sc = [{"titulo": str(s.get("titulo", ""))[:90], "fala": str(s.get("fala", ""))[:500], "texto": str(s.get("texto", ""))[:140], "imagem": s.get("imagem", "")} for s in sc][:10]; imgs = {}
    clips = {}
    for k, fid in (c.task.params.get("clipes") or {}).items():
        f = c.db.get(File, fid)
        if f and f.client_id == c.task.client_id and int(k) < len(sc): clips[int(k)] = bytes(f.data_blob)
    if providers.has_image(c.db):
        for i, s in enumerate(sc[:5]):
            if s["imagem"] and i not in clips:
                try: c.db.commit(); imgs[i] = providers.image(s["imagem"], c.agent.id, c.task.id)[0]
                except providers.NoProvider: break
    size = {"vertical": (720, 1280), "horizontal": (1280, 720), "quadrado": (720, 720)}[c.task.params.get("proporcao", "vertical")]
    c.db.commit(); mp4, srt, info = media.render_video(sc, c.colors, c.name, size, c.task.params.get("narracao", True), imgs, clips, c.task.params.get("som_clipes", True))
    if not info["duracao"] or info["bytes"] < 5000: raise RuntimeError("O arquivo de vídeo gerado não passou na verificação.")
    c.save(f"Vídeo {c.name}.mp4", "video/mp4", mp4); c.save(f"Legendas {c.name}.srt", "application/x-subrip", srt.encode()); c.data["video"] = info
    return f"## Vídeo renderizado: {c.name}\n\n- Arquivo MP4 verificado: {str(info['duracao']).replace('.', ',')} s, {info['largura']}x{info['altura']}, {info['bytes'] // 1024} KB\n- Narração: {'som original dos clipes' if all(s.get('som') for s in sc) else 'som original dos clipes e voz sintética nas demais cenas' if any(s.get('som') for s in sc) else 'voz sintética em português (eSpeak NG)' if info['audio'] else 'não incluída neste arquivo'}\n- Legendas embutidas e também em arquivo SRT\n- {len(sc)} cena(s): {len(clips)} com clipe enviado por você, {len(imgs)} com imagem gerada por IA; as demais usam composição gráfica animada\n\n### Cenas\n" + "\n".join(f"{i + 1}. {s['titulo']}: {s['fala']}" for i, s in enumerate(sc))


def l_seo(c):
    r = c.data.get("seo")
    if not r: raise Missing("Informe o endereço do site para a auditoria." if not url_of(c) else c.facts[-1].strip("[]"), "dado")
    bad = sorted((i for i in r["itens"] if not i["ok"]), key=lambda i: -i["peso"])
    return "\n".join([f"## Auditoria de SEO: {r['url']}", "", f"**Nota técnica: {r['nota']} de 100**, com {len(r['itens'])} verificações na página inicial.", "", "### Corrigir nesta ordem"] + ([f"{n}. **{i['nome']}** (medido: {i['medido']}). {i['acao']}" for n, i in enumerate(bad, 1)] or ["Nenhuma falha técnica nas verificações feitas."]) +
                     ["", "### Em ordem"] + [f"- {i['nome']}: {i['medido']}" for i in r["itens"] if i["ok"]] + ["", "A auditoria cobre o HTML de uma página. Posição no Google e tráfego dependem do Search Console."])


def l_terms(c):
    t = c.data.get("termos")
    if not t: raise Missing("Informe um site com conteúdo para extrair as palavras-chave.", "dado")
    h = norm(" ".join(x for _, x in c.data["site"]["titulos"]) + " " + c.data["site"]["titulo"])
    return "\n".join(["## Palavras-chave presentes no site", "", "| Termo | Repetições | Está nos títulos? |", "|---|---|---|"] + [f"| {k} | {v} | {'sim' if norm(k) in h else 'não'} |" for k, v in t] + ["", "Volume de busca e concorrência exigem dados do Google Search Console ou do Planejador de Palavras-chave; esses números não foram estimados aqui."])


def l_leads(c):
    es = c.data.get("empresas")
    if es is None: raise Missing("Informe segmento e cidade no pedido. Exemplo: \"encontre restaurantes em Campinas\"." if not c.task.params.get("cidade") else c.facts[-1].strip("[]"), "dado")
    L, new = [f"## Potenciais clientes: {c.task.params.get('segmento')} em {c.task.params.get('cidade')}", ""], 0
    for e in es:
        why, s = [], 40
        if not e["site"]: s += 25; why.append("sem site cadastrado")
        if not e["instagram"]: s += 15; why.append("sem Instagram cadastrado")
        if e["telefone"] or e["email"]: s += 20; why.append("tem contato público")
        if not c.db.query(Lead).filter_by(company=e["empresa"], city=e["cidade"]).first():
            new += 1; c.db.add(Lead(company=e["empresa"], segment=e["segmento"], city=e["cidade"], website=e["site"], contact=e["telefone"] or e["email"], source=e["url"], score=s, score_why="; ".join(why), agent_id=c.agent.id, notes=e["endereco"], next_action="Verificar se os dados continuam atuais e qualificar"))
        L.append(f"- **{e['empresa']}** ({s} pontos): {', '.join(why) or 'cadastro completo'}. {e['telefone'] or e['email'] or 'Sem contato público'}. [Origem]({e['url']})")
    L += ["", f"{len(es)} empresa(s) encontrada(s), {new} nova(s) no CRM. A pontuação mede apenas lacunas de presença digital no cadastro público; confirme antes do contato. Nenhuma mensagem foi enviada.", "Dados: © colaboradores do OpenStreetMap (ODbL)."]
    return "\n".join(L)


def l_proposal(c):
    lead = c.db.get(Lead, c.task.params["lead_id"]) if c.task.params.get("lead_id") else None; who = lead.company if lead else c.name if c.client else None
    if not who: raise Missing("Indique o cliente ou o potencial cliente da proposta.", "dado")
    sv = c.task.params.get("servicos") or ["Diagnóstico de presença digital", "Calendário editorial mensal", "Peças visuais e legendas", "Relatório mensal com métricas registradas"]
    return "\n".join([f"## Proposta comercial: {who}", "", "### Situação observada", (f"{who} atua em {lead.segment} em {lead.city}. Pontos do cadastro público: {lead.score_why or 'a verificar'}." if lead else f"{who} atua em {c.client.segment or 'segmento a confirmar'}."), "", "### Escopo"] + [f"- {s}" for s in sv] +
                     ["", "### Como trabalhamos", "- Todo conteúdo passa por revisão interna e pela sua aprovação antes de ser publicado.", "- Você acompanha projetos, arquivos e relatórios no portal do cliente.", "", "### Investimento", ops.cents(lead.value_cents) + " por mês" if lead and lead.value_cents else "A definir com o proprietário da LENIX.", "", "### Condições", "- Verba de anúncios, quando houver, é paga pelo cliente diretamente à plataforma.", "- Trabalhamos com metas e medição. Não garantimos número de seguidores ou de vendas.", "- Validade: 15 dias."])


def l_ret(c):
    L = ["## Relacionamento e retenção", ""]; R = c.data["retencao"]
    if not R: raise Missing("Não há clientes ativos para analisar.", "dado")
    for x, s in R: L.append(f"- **{x.name}**: {'; '.join(s) if s else 'sem sinal de risco nos registros'}. " + ("Próximo passo: conversar com o cliente e resolver o primeiro item." if s else "Próximo passo: enviar o relatório do mês."))
    return "\n".join(L)


def l_merge(c):
    if not c.deps: raise Missing("Não há entregas revisadas para consolidar.", "dependencia")
    n = {a.id: a for a in c.db.query(Agent)}; L = [f"# {c.task.title}", ""]
    P = c.db.get(Project, c.task.project_id) if c.task.project_id else None
    if P: L += [f"**Objetivo:** {P.goal}", ""]
    for d in c.deps: L += [f"_Produzido por {n[d.agent_id].name}, {n[d.agent_id].role}_" if d.agent_id in n else "", "", d.output, "", "---", ""]
    return "\n".join(L)


def l_tech(c):
    e = c.data["erros"]; L = ["## Situação técnica", ""] + ([f"- **{x.source}** ({x.count}x, último em {x.last_at:%d/%m %H:%M} UTC): {x.message[:300]}" for x in e] or ["Nenhum erro aberto no registro do sistema."])
    b = c.db.query(Backup).order_by(Backup.id.desc()).first(); L += ["", f"Último backup: {b.created_at:%d/%m/%Y %H:%M} UTC, {b.rows} registros." if b else "Nenhum backup foi feito ainda."]
    return "\n".join(L)


def l_innov(c):
    r = c.data.get("repos")
    if not r: raise Missing("A pesquisa no GitHub não respondeu agora. " + (c.facts[-1] if c.facts else ""), "rede")
    for x in r[:5]:
        if not c.db.query(Finding).filter_by(url=x["url"]).first(): c.db.add(Finding(lab="inovacao", title=x["repo"], content=x["descricao"], url=x["url"], evidence={"estrelas": x["estrelas"], "licenca": x["licenca"]}, agent_id=c.agent.id))
    return "\n".join(["## Ferramentas abertas encontradas", ""] + [f"- [{x['repo']}]({x['url']}): {x['descricao']} ({ops.num(x['estrelas'])} estrelas, licença {x['licenca']})" for x in r] + ["", "Nenhuma foi instalada. O próximo passo é avaliar licença, código e riscos em Laboratórios > Inovação."])


def l_comp(c):
    r = c.data["concorrentes"]
    if not r: raise Missing("Cadastre concorrentes com site ou canal público para comparar.", "dado")
    L = ["## Concorrentes observados", ""]
    for o in r:
        L += [f"### {o['nome']}"] + ([f"- Promessa na página: {o.get('titulo', '')}. {o.get('descricao', '')}", f"- Temas mais repetidos: {', '.join(o['termos']) or 'não identificados'}", f"- Volume de texto na página: {o['palavras']} palavras"] if "palavras" in o else [])
        if o.get("youtube"): y = o["youtube"]; L.append(f"- YouTube: {ops.num(y['seguidores'])} inscritos, média de {ops.num(y['media_views_recentes'])} visualizações nos vídeos recentes")
        L.append("")
    sets = [set(o.get("termos", [])) for o in r if o.get("termos")]
    if len(sets) > 1: L.append("**Temas comuns a todos:** " + (", ".join(sorted(set.intersection(*sets))) or "nenhum, o que indica posicionamentos distintos") + ".")
    return "\n".join(L + ["", "Foram usadas apenas páginas públicas. Nenhum conteúdo foi copiado."])


def l_trend(c):
    n, v = c.data.get("noticias"), c.data.get("videos")
    if not (n or v): raise Missing("As fontes públicas não responderam. " + " ".join(c.facts)[:300], "rede")
    L = [f"## Sinais recentes: {topic(c)}", ""]
    if n: L += ["### Notícias"] + [f"- [{x['titulo']}]({x['url']}) ({x['data'][:16]})" for x in n] + [""]
    if v:
        import statistics as st
        L += ["### Em alta no YouTube Brasil", f"- Duração mediana: {int(st.median(x['segundos'] for x in v))} s", f"- Títulos com número: {sum(bool(re.search(r'\d', x['titulo'])) for x in v)} de {len(v)}", f"- Títulos com pergunta: {sum('?' in x['titulo'] for x in v)} de {len(v)}"] + [f"- [{x['titulo']}]({x['url']}): {ops.num(x['views'])} visualizações" for x in v[:8]]
        c.db.add(Finding(lab="viral", title=f"Amostra de {len(v)} vídeos em alta em {now():%d/%m/%Y}", content="\n".join(L[-11:]), evidence={"amostra": len(v)}, agent_id=c.agent.id))
    return "\n".join(L + ["", "São sinais observados, não tendência comprovada."])


def l_ads(c):
    a = c.data["ads"]
    if not any(x.impressions for x in a): raise Missing("Sem IA, o setor só analisa campanhas com números informados. Nenhuma campanha tem dados.", "sem_ia")
    L = ["## Análise de campanhas", "", "| Campanha | CTR | Conversão | Custo por conversão | Retorno |", "|---|---|---|---|---|"]
    for x in a:
        if x.impressions: L.append(f"| {x.name} | {ops.pct(x.clicks, x.impressions)}% | {ops.pct(x.conversions, x.clicks) if x.clicks else 'sem dados'}% | {ops.cents(x.spend_cents / x.conversions) if x.conversions else 'sem conversões'} | {round(x.revenue_cents / x.spend_cents, 2) if x.spend_cents else 'sem gasto'} |")
    return "\n".join(L + ["", "Valores de gasto e receita foram informados pelo cliente. A LENIX não realiza gastos com anúncios."])


def l_comm(c):
    r = c.data["inter"]
    if not r: raise Missing("Não há comentários pendentes.", "dado")
    from collections import Counter
    L = ["## Triagem de comentários", ""] + [f"- {k}: {v}" for k, v in Counter(i.category for i in r).most_common()] + ["", "### Responder primeiro"] + [f"- {i.author}: \"{i.text[:160]}\" ({i.category})" for i in r if i.category in ("reclamacao", "interesse")][:10]
    return "\n".join(L)


def l_exp(c):
    L = c.data["exp"]
    if not L: raise Missing("Nenhum experimento cadastrado. Com IA ativa, a equipe propõe versões; sem IA, cadastre o experimento em Laboratórios.", "sem_ia")
    return "\n".join(["## Resultado dos experimentos", ""] + [f"- **{e.title}** ({'conclusivo' if r['conclusivo'] else 'inconclusivo'}): {r['motivo']}" for e, r in L])


class Missing(Exception):
    """Falta algo para executar. `code`: sem_ia | dado | dependencia | rede."""
    def __init__(self, msg, code="dado"): super().__init__(msg); self.code = code


# ================= gravação da resposta da IA =================
def s_script(c, j):
    sc = [s for s in j.get("cenas", []) if isinstance(s, dict) and s.get("fala")][:10]
    if not sc: raise ValueError("roteiro sem cenas")
    c.task.params = {**c.task.params, "cenas": sc}
    return f"## Roteiro: {j.get('titulo', c.task.title)}\n\n**Ideia central:** {j.get('ideia', '')}\n\n" + "\n\n".join(f"### Cena {i}. {s.get('titulo', '')}\n**Na tela:** {s.get('texto', '')}\n\n**Fala:** {s['fala']}\n\n**Imagem:** {s.get('imagem', '')}" for i, s in enumerate(sc, 1)) + "\n\n_Este documento é um roteiro. O vídeo só existe quando a tarefa de vídeo gera o arquivo MP4._"


def s_calendar(c, j):
    ps = [p for p in j.get("publicacoes", []) if isinstance(p, dict) and p.get("legenda")][:20]
    if not ps: raise ValueError("calendário sem publicações")
    L = [f"## Calendário editorial: {c.name}", "", j.get("estrategia", ""), ""]; acc = accounts(c) if c.client else []; made = 0
    for p in ps:
        day = max(1, min(60, int(p.get("dia", 1) or 1))); when = (now() + timedelta(days=day)).replace(hour=15, minute=0, second=0, microsecond=0); tags = [str(h) for h in (p.get("hashtags") or [])][:10]
        if c.client:
            a = next((x for x in acc if norm(x.platform) == norm(str(p.get("plataforma", "")))), acc[0] if acc else None); made += 1
            c.db.add(Post(client_id=c.client.id, account_id=a.id if a else None, title=str(p.get("titulo", ""))[:300], format=str(p.get("formato", "imagem"))[:30], caption=str(p["legenda"]), hashtags=tags, idea=str(p.get("ideia", "")), task_id=c.task.id, scheduled_at=when, status="rascunho"))
        L += [f"### Dia {day}. {p.get('titulo', '')} ({p.get('formato', '')})", p.get("ideia", ""), "", p["legenda"], "", " ".join(tags), ""]
    if made: L.append(f"_{made} rascunho(s) gravado(s) em Redes sociais. Nada foi publicado._")
    return "\n".join(str(x) for x in L)


def s_creative(c, j):
    ps = [p for p in j.get("pecas", []) if isinstance(p, dict) and p.get("titulo")]
    if not ps: raise ValueError("sem peças")
    c.task.params = {**c.task.params, "pecas": ps}; return make_creatives(c, ps) + ("\n\n**Direção de arte:** " + str(j["direcao"]) if j.get("direcao") else "")


def s_comm(c, j):
    n = 0; by = {i.id: i for i in c.data["inter"]}
    for r in j.get("respostas", []):
        i = by.get(int(r.get("id", 0) or 0))
        if i and r.get("resposta"): i.reply, i.category, i.status = str(r["resposta"])[:1000], str(r.get("categoria") or i.category)[:30], "aprovacao"; n += 1
    return (l_comm(c) if c.data["inter"] else "## Comunidade") + f"\n\n### Respostas preparadas\n{n} resposta(s) aguardando aprovação antes do envio.\n\n" + str(j.get("analise", ""))


def s_finding(lab):
    def f(c, j):
        L = [str(j.get("analise", "")), ""]
        for x in j.get("ideias", [])[:8]:
            if isinstance(x, dict) and x.get("titulo"):
                c.db.add(Finding(lab=lab, title=str(x["titulo"])[:400], content=str(x.get("descricao", "")), evidence={"como_testar": str(x.get("como_testar", ""))}, client_id=c.task.client_id, agent_id=c.agent.id)); L += [f"### {x['titulo']}", str(x.get("descricao", "")), f"**Como testar:** {x.get('como_testar', '')}", ""]
        return "\n".join(L).strip()
    return f


def s_exp(c, j):
    vs = [{"name": str(v.get("nome"))[:40], "idea": str(v.get("ideia", ""))} for v in j.get("versoes", []) if isinstance(v, dict) and v.get("nome")][:5]
    if len(vs) < 2: raise ValueError("experimento precisa de duas versões")
    m = j.get("metrica") if j.get("metrica") in ("retention", "views", "likes", "comments", "shares", "saves") else "views"
    c.db.add(Experiment(client_id=c.task.client_id, title=str(j.get("titulo", c.task.title))[:300], hypothesis=str(j.get("hipotese", "")), metric=m, variants=vs))
    return f"## Experimento: {j.get('titulo', '')}\n\n**Hipótese (não comprovada):** {j.get('hipotese', '')}\n\n**Métrica:** {m}\n\n" + "\n".join(f"- **{v['name']}**: {v['idea']}" for v in vs) + "\n\nCada versão precisa de pelo menos 3 publicações medidas para haver conclusão."


def s_brand(c, j):
    col = [x for x in j.get("cores", []) if media.is_hex(x)]
    if col and c.brand is not None and not c.brand.colors: c.task.params = {**c.task.params, "paleta": media.palette(c.name, "", col[0])}; c.deps = [NS(params=c.task.params), *c.deps]
    return l_brand(c) + "\n\n### Conceito\n" + str(j.get("conceito", "")) + "\n\n### Direção de imagem\n" + str(j.get("direcao", ""))


# ================= registro dos tipos =================
K = {}
def kind(k, label, gather=(), ask="", local=None, as_json=None, store=None, check=(), minlen=250, local_only=False, criteria=()):
    K[k] = NS(key=k, label=label, gather=gather, ask=ask, local=local, as_json=as_json, store=store, check=check, minlen=minlen, local_only=local_only, criteria=list(criteria))


SRC = "Use só os fatos coletados. Cite a fonte ao lado de cada fato. O que for sua inferência, marque como \"hipótese\"."
kind("pesquisa_mercado", "Pesquisa de mercado", (g_news, g_wiki, g_site), "Escreva um estudo curto: contexto do mercado, público e demanda, riscos, três conclusões acionáveis. " + SRC, check=("fontes",), criteria=["Fatos com fonte", "Conclusões acionáveis"])
kind("tendencias", "Pesquisa de tendências", (g_news, g_videos), "Aponte até cinco tendências, com evidência, e como a marca pode usar cada uma. " + SRC, l_trend, check=("fontes",), criteria=["Evidência por tendência"])
kind("concorrentes", "Análise de concorrentes", (g_competitors, g_site), "Compare os concorrentes observados: promessa, temas, pontos fortes, lacunas. Termine com três oportunidades. Não copie textos. " + SRC, l_comp, check=("fontes",), criteria=["Só informação pública", "Oportunidades concretas"])
kind("posicionamento", "Posicionamento", (g_site,), "Defina: público prioritário, problema, promessa única, razões para acreditar, o que a marca não é, frase de posicionamento de até 20 palavras.", criteria=["Promessa específica", "Coerente com o cadastro da marca"])
kind("oportunidades", "Oportunidades e nichos", (g_news, g_business), "Liste até cinco oportunidades ou nichos com evidência, esforço, risco e primeiro passo. " + SRC, criteria=["Evidência e primeiro passo"])
kind("analise_dados", "Análise de dados", (g_metrics,), "Interprete as métricas: o que mudou, por que pode ter mudado (marque como hipótese), o que fazer. Não invente números; repita só os fornecidos.", l_metrics, criteria=["Números iguais aos registros"])
kind("marca", "Identidade visual", (), "", l_brand, '{"conceito":"2 parágrafos","direcao":"direção de fotografia e ilustração","cores":["#RRGGBB cor principal sugerida"]}', s_brand, ("arquivo",), criteria=["Logo em vetor", "Paleta com contraste"])
kind("criativo", "Peças visuais", (), "Crie de 1 a 3 peças. Título de até 8 palavras, texto de até 16 palavras, chamada de até 4 palavras. Em \"imagem\", descreva em inglês a foto de fundo, sem texto escrito nela.", l_creative, '{"pecas":[{"titulo":"","texto":"","chamada":"","imagem":""}],"direcao":""}', s_creative, ("arquivo",), 60, criteria=["Arquivo de imagem gerado", "Texto curto e legível"])
kind("roteiro", "Roteiro", (), "Escreva o roteiro de um vídeo de 20 a 45 segundos, 4 a 7 cenas. A primeira cena prende a atenção em 3 segundos. Fala natural, até 25 palavras por cena. Em \"imagem\", descreva a cena em inglês.", None, '{"titulo":"","ideia":"","cenas":[{"titulo":"até 6 palavras","texto":"texto curto na tela","fala":"","imagem":""}]}', s_script, criteria=["Gancho nos 3 primeiros segundos", "Cenas filmáveis"])
kind("video", "Vídeo", (), "", l_video, check=("arquivo",), minlen=80, local_only=True, criteria=["Arquivo MP4 verificado", "Legendas sincronizadas"])
kind("calendario", "Calendário editorial", (g_metrics,), "Monte um calendário de 6 a 10 publicações para as próximas duas semanas, variando objetivo e formato. Legendas prontas para uso, primeira linha forte, até 6 hashtags relevantes.", None, '{"estrategia":"","publicacoes":[{"dia":1,"plataforma":"instagram","formato":"imagem|video|reels|story","titulo":"","ideia":"","legenda":"","hashtags":["#"]}]}', s_calendar, criteria=["Legendas prontas", "Formatos variados"])
kind("textos", "Textos", (), "Escreva os textos pedidos, prontos para uso, com duas alternativas para o principal. Nada de exagero ou promessa sem prova.", criteria=["Pronto para uso", "Tom da marca"])
kind("anuncios", "Plano de anúncios", (g_ads,), "Planeje a campanha: objetivo, públicos, mensagens, criativos necessários, estrutura, métricas e critério de corte. Não defina verba: diga que depende de orçamento e autorização do cliente.", l_ads, criteria=["Sem gasto autorizado", "Métrica e critério de corte"])
kind("seo", "Auditoria de SEO", (g_seo,), "Com base na auditoria técnica, escreva o plano de correção em ordem de impacto, com o texto sugerido de título e descrição da página. Mantenha os valores medidos.", l_seo, check=("fontes",), criteria=["Valores medidos na página"])
kind("palavras_chave", "Palavras-chave", (g_terms,), "Agrupe palavras-chave por intenção de busca e proponha oito pautas. Não invente volume de busca; diga onde conferir.", l_terms, criteria=["Sem volume inventado"])
kind("prospeccao", "Prospecção", (g_business,), "", l_leads, check=("fontes",), minlen=80, local_only=True, criteria=["Empresas com origem verificável"])
kind("proposta", "Proposta comercial", (g_site,), "Escreva a proposta: situação observada, objetivo, escopo, etapas, o que o cliente precisa fornecer, condições. Se não houver valor definido, escreva \"a definir\". Nunca garanta resultado.", l_proposal, criteria=["Escopo claro", "Sem garantia de resultado"])
kind("retencao", "Retenção", (g_retention,), "Avalie o risco por cliente a partir dos sinais e proponha a próxima conversa com cada um.", l_ret, minlen=80, criteria=["Baseado em sinais registrados"])
kind("consolidacao", "Entrega final", (), "Consolide as entregas da equipe em um documento único para o proprietário: resumo em 5 linhas, decisões, plano de execução com responsáveis e próximos passos. Resolva contradições e diga quais eram. Não acrescente fatos novos.", l_merge, criteria=["Fiel às entregas", "Próximos passos"])
kind("relatorio", "Relatório", (), "", l_report, minlen=80, local_only=True, criteria=["Só registros do banco"])
kind("diagnostico", "Diagnóstico da empresa", (g_report,), "", l_health, minlen=60, local_only=True, criteria=["Só registros do banco"])
kind("tecnologia", "Tecnologia", (g_errors,), "Diagnostique os erros registrados: causa provável, correção proposta e teste que comprova. Não afirme que corrigiu.", l_tech, minlen=60, criteria=["Causa e teste"])
kind("crescimento", "Estratégia de crescimento", (g_metrics, g_exp), "Escreva a estratégia de crescimento orgânico da conta: diagnóstico pelos números, próximo marco, três apostas com hipótese e métrica, rotina semanal. O alvo de 1.000.000 de seguidores é meta, nunca garantia. Sem compra de seguidores nem robôs.", l_growth, criteria=["Diagnóstico pelos números", "Sem garantia"])
kind("viral", "Estudo de viralização", (g_videos, g_news), "Analise padrões de gancho, formato, duração e título nos dados e proponha ideias originais.", l_trend, '{"analise":"markdown","ideias":[{"titulo":"","descricao":"","como_testar":""}]}', s_finding("viral"), criteria=["Ideias testáveis"])
kind("experimento", "Experimento de conteúdo", (g_exp, g_metrics), "Proponha um experimento com 2 a 5 versões que mudem uma única variável.", l_exp, '{"titulo":"","hipotese":"","metrica":"retention|views|likes|comments|shares|saves","versoes":[{"nome":"A","ideia":""}]}', s_exp, minlen=80, criteria=["Uma variável por vez"])
kind("comunidade", "Comunidade", (g_inter,), "Classifique cada item e escreva uma resposta curta, humana e no tom da marca. Reclamação: reconheça e indique o próximo passo, sem prometer reembolso.", l_comm, '{"analise":"","respostas":[{"id":0,"categoria":"","resposta":""}]}', s_comm, minlen=60, criteria=["Tom da marca", "Nada enviado sem aprovação"])
kind("distribuicao", "Plano de distribuição", (g_news,), "Planeje a distribuição: parcerias, colaborações, divulgação cruzada e comunidades. Sem spam nem interação falsa.", None, '{"analise":"markdown","ideias":[{"titulo":"","descricao":"","como_testar":""}]}', s_finding("distribuicao"), criteria=["Sem spam"])
kind("negocios", "Novos negócios", (g_news, g_wiki), "Proponha oportunidades de produto ou serviço com demanda, modelo de receita, custo e maior risco. Tudo depende da aprovação do proprietário.", None, '{"analise":"markdown","ideias":[{"titulo":"","descricao":"","como_testar":""}]}', s_finding("negocios"), criteria=["Risco explícito"])
kind("inovacao", "Pesquisa de inovação", (g_github,), "Avalie quais ferramentas merecem teste, para qual departamento e por quê. Considere licença e custo zero. Nada foi instalado.", l_innov, check=("fontes",), minlen=80, criteria=["Licença e custo avaliados"])
kind("geral", "Tarefa geral", (), "Execute o pedido com profundidade e termine com próximos passos.", criteria=["Atende ao pedido"])


def brand_text(b: Brand | None, cl: Client | None):
    if not cl: return "Trabalho interno da LENIX."
    L = [f"Cliente: {cl.name}. Segmento: {cl.segment or 'não informado'}. Site: {cl.website or 'não informado'}."]
    if b:
        for k, v in (("Identidade visual", b.visual), ("Tom de voz", b.tone), ("Público", b.audience), ("Posicionamento", b.positioning), ("Linguagem", b.language), ("Valores", b.values), ("Temas permitidos", ", ".join(b.allowed_topics or [])), ("TEMAS PROIBIDOS", ", ".join(b.forbidden_topics or [])),
                     ("Diretrizes", b.guidelines), ("Objetivos", b.objectives), ("Diferenciais", b.differentials), ("Concorrentes", ", ".join(b.competitors or [])), ("Personalidade", b.personality)):
            if v: L.append(f"{k}: {v}")
    if len(L) == 1: L.append("O cadastro de marca está vazio: aponte as lacunas em vez de supor.")
    return "\n".join(L)


# Promessas que não podem sair da empresa, com exceção das frases que negam a garantia
PROMISE = re.compile(r"\b(garant\w*|promet\w*)\b[^.\n]{0,60}\b(seguidores|vendas|resultados?|viraliza\w*|lucro|primeir[oa] (lugar|posi))", re.I)
NEG = re.compile(r"\b(n[ãa]o|nunca|sem|jamais|nem)\b", re.I)
HOLE = re.compile(r"\[(?:inserir|nome|empresa|data|valor|preencher|seu|sua|xx)[^\]]{0,40}\]|lorem ipsum|\bXXX+\b", re.I)


def checks(t: Task, brand, files, sources):
    """Verificações objetivas. A entrega só segue se todas as críticas passarem."""
    k = K[t.kind]; o = t.output; C = [{"nome": "Conteúdo suficiente", "ok": len(o) >= k.minlen, "critica": True, "detalhe": f"{len(o)} caracteres"}]
    bad = [m.group(0) for m in PROMISE.finditer(o) if not NEG.search(o[max(0, m.start() - 40): m.end()])]
    C.append({"nome": "Sem promessa de resultado garantido", "ok": not bad, "critica": True, "detalhe": "; ".join(bad[:2])})
    h = HOLE.search(o); C.append({"nome": "Sem campos por preencher", "ok": not h, "critica": True, "detalhe": h.group(0) if h else ""})
    forb = [x for x in (brand.forbidden_topics if brand else []) if x.strip() and re.search(rf"\b{re.escape(norm(x.strip()))}\b", norm(o))]
    if brand and brand.forbidden_topics: C.append({"nome": "Respeita os temas proibidos da marca", "ok": not forb, "critica": True, "detalhe": ", ".join(forb)})
    if "arquivo" in k.check: C.append({"nome": "Arquivos gerados e gravados", "ok": bool(files) and all(f.size > 0 for f in files) and any(f.size > 1000 for f in files), "critica": True, "detalhe": ", ".join(f.name for f in files)})
    if "fontes" in k.check: C.append({"nome": "Fontes registradas", "ok": bool(sources), "critica": t.kind != "inovacao" and not config.ARTIFACT, "detalhe": f"{len(sources)} fonte(s)" + (" (sem internet no modo página)" if config.ARTIFACT else "")})
    return C
