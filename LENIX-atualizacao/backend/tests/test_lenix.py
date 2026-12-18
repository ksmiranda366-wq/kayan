import io, json, threading
from datetime import date, timedelta
import pytest
from tests import fake
from tests.conftest import URL, C, ok
from urllib.parse import unquote


def now_():
    from app.db import now; return now()


def run():
    from app import engine; return engine.drain()


def db():
    from app.db import Session; return Session()


# ---------- autenticação e segurança ----------
def test_instalacao_login_e_sessao(app, new):
    a = new(); assert ok(a.get("/api/setup"))["configurado"] is False
    assert a.get("/api/state").status_code == 401
    assert a.post("/api/setup", json={"nome": "K", "email": "x", "senha": "curta"}).status_code == 422
    ok(a.post("/api/setup", json={"nome": "Kayan", "email": "ceo@lenix.com", "senha": "senha-forte-1"})); assert ok(a.get("/api/me"))["role"] == "owner"
    b = new(); assert b.post("/api/setup", json={"nome": "Intruso", "email": "i@x.com", "senha": "senha-forte-1"}).status_code == 409
    assert b.post("/api/login", json={"email": "ceo@lenix.com", "senha": "errada"}).status_code == 401
    ok(b.post("/api/login", json={"email": "CEO@lenix.com", "senha": "senha-forte-1"})); ok(b.post("/api/logout")); assert b.get("/api/me").status_code == 401
    with db() as s:
        from app.models import User; assert "senha-forte" not in s.query(User).first().password_hash


def test_codigo_de_instalacao_obrigatorio_fora_do_local(app, new, monkeypatch):
    from app import config; monkeypatch.setattr(config, "SETUP_CODE", "abc"); d = {"nome": "Kayan", "email": "ceo@lenix.com", "senha": "senha-forte-1"}
    assert new().post("/api/setup", json=d).status_code == 403; ok(new().post("/api/setup", json={**d, "codigo": "abc"}))


def test_instalacao_recusada_atras_de_proxy_sem_codigo(app, new):
    assert new().post("/api/setup", json={"nome": "Intruso", "email": "i@x.com", "senha": "senha-forte-1"}, headers={"x-forwarded-for": "127.0.0.1"}).status_code == 403


def test_bloqueio_de_forca_bruta(ceo, new):
    c = new(); s = [c.post("/api/login", json={"email": "ceo@lenix.com", "senha": "x"}).status_code for _ in range(10)]; assert s[0] == 401 and s[-1] == 429


def test_csrf_e_cabecalhos(ceo):
    r = ceo.post("/api/command", json={"texto": "oi"}, headers={"x-lenix": "0"}); assert r.status_code == 403
    r = ceo.get("/api/health"); assert "frame-ancestors 'none'" in r.headers["content-security-policy"] and r.headers["x-content-type-options"] == "nosniff"


def test_troca_de_senha_derruba_outras_sessoes(ceo, new):
    b = new(); ok(b.post("/api/login", json={"email": "ceo@lenix.com", "senha": "senha-forte-1"})); ok(ceo.post("/api/password", json={"atual": "senha-forte-1", "nova": "outra-senha-22"})); assert b.get("/api/me").status_code == 401; ok(ceo.get("/api/me"))


def test_ssrf_bloqueado(monkeypatch):
    from app import config, security; monkeypatch.setattr(config, "ALLOW_PRIVATE_FETCH", False)
    for u in ("http://127.0.0.1/", "http://169.254.169.254/latest", "http://localhost:8000/", "file:///etc/passwd", "http://[::1]/", "http://10.0.0.1/"):
        with pytest.raises(security.FetchBlocked): security.safe_get(u)


def test_credenciais_cifradas_e_nunca_devolvidas(ai, cli):
    with db() as s:
        from app.models import Provider; assert "k" != s.query(Provider).first().key_enc and len(s.query(Provider).first().key_enc) > 40
    assert "key_enc" not in ai.get("/api/providers").text
    a = ok(ai.post("/api/accounts", json={"cliente_id": cli, "plataforma": "instagram", "perfil": "@aurora"})); r = ai.post(f"/api/accounts/{a['id']}/connect", json={"token": "token-bom-123"}); assert "token-bom" not in r.text and "token_enc" not in r.text


# ---------- organização ----------
def test_doze_andares_departamentos_e_funcionarios(ceo):
    s = ok(ceo.get("/api/state")); assert {u["andar"] if "andar" in u else u["floor"] for u in s["unidades"]} == set(range(1, 13)); assert len(s["unidades"]) == 22 and len(s["agentes"]) == 76
    assert all(any(a["unidade"] == u["slug"] for a in s["agentes"]) for u in s["unidades"]); assert {a["estado"] for a in s["agentes"]} == {"livre"}
    for a in s["agentes"]:
        x = ok(ceo.get(f"/api/agents/{a['id']}")); assert x["specialties"] and x["policy"]["nunca"] and x["tools"] and x["habilidades"]; assert x["superior"] or x["unit_slug"] in ("presidencia", "auditoria")
        assert x["desempenho"]["qualidade"] is None and x["desempenho"]["concluidas"] == 0        # sem trabalho, sem nota
    from app import kinds; every = {k for a in s["agentes"] for k in ok(ceo.get(f"/api/agents/{a['id']}"))["kinds"]}; assert every == set(kinds.K)


def test_governanca_de_ferramentas(ceo, cli):
    """Um agente não usa ferramenta fora do cargo."""
    from app import kinds; from app.models import Agent, Task
    with db() as s:
        a = s.query(Agent).filter_by(role="Redator Publicitário").first(); c = kinds.Ctx(s, Task(params={}), a, None, None, [])
        with pytest.raises(PermissionError): c.use("gerar_video", lambda: 1)


# ---------- sem IA ----------
def test_sem_ia_produz_o_que_e_possivel_e_bloqueia_o_resto(ceo, cli):
    r = ok(ceo.post("/api/command", json={"texto": "Prepare uma campanha para o Café Aurora"})); p = r["projeto"]; assert p["cliente"] == "Café Aurora" and p["total"] == 11
    run(); d = ok(ceo.get(f"/api/projects/{p['id']}")); st = {t["kind"]: t["status"] for t in d["lista"]}
    assert st["marca"] == "concluida" and st["textos"] == "fila" and st["posicionamento"] == "fila" and st["pesquisa_mercado"] == "bloqueada" and st["consolidacao"] == "fila"
    assert any("Logo" in f["name"] for f in d["arquivos"]); assert d["status"] == "ativo"
    b = next(t for t in d["lista"] if t["kind"] == "pesquisa_mercado"); assert b["blocked_code"] == "sem_ia" and not b["tem_entrega"]


def test_cadastrar_ia_desbloqueia_e_conclui_o_projeto(ceo, cli):
    p = ok(ceo.post("/api/command", json={"texto": "Prepare uma campanha para o Café Aurora"}))["projeto"]; run()
    ok(ceo.post("/api/r/competitors", json={"client_id": cli, "name": "Rival", "url": URL + "/site"})); a = ok(ceo.post("/api/accounts", json={"cliente_id": cli, "plataforma": "instagram", "perfil": "aurora"})); ok(ceo.post(f"/api/accounts/{a['id']}/metrics", json={"dia": str(date.today() - timedelta(days=2)), "followers": 900}))
    ok(ceo.post("/api/providers", json={"preset": "outro", "base_url": URL + "/v1", "model": "m", "chave": "k", "free_confirmed": True, "rpm": 1000, "rpd": 9999})); run()
    d = ok(ceo.get(f"/api/projects/{p['id']}")); st = {t["kind"]: (t["status"], t["blocked_reason"]) for t in d["lista"]}; assert st["consolidacao"][0] == "aprovacao", st
    v = next(f for f in d["arquivos"] if f["mime"] == "video/mp4"); raw = ceo.get(f"/api/file/{v['id']}", headers={"range": "bytes=0-99"}); assert raw.status_code == 206 and len(raw.content) == 100 and b"ftyp" in raw.content
    ap = ok(ceo.get("/api/approvals")); f = next(x for x in ap if x["kind"] == "entrega_final"); ok(ceo.post(f"/api/approvals/{f['id']}", json={"aprovar": True})); d = ok(ceo.get(f"/api/projects/{p['id']}")); assert d["status"] == "concluido" and d["progresso"] == 100 and d["final_output"]
    assert ceo.post(f"/api/approvals/{f['id']}", json={"aprovar": True}).status_code == 400
    with db() as s:
        from app.models import Review; kinds_ = {r.kind for r in s.query(Review)}; assert kinds_ == {"qualidade", "auditoria"}; assert all(r.agent_id != r.reviewer_id for r in s.query(Review))


# ---------- multiagente com IA simulada ----------
def test_diretoria_planeja_valida_e_ignora_tarefas_invalidas(ai, cli):
    r = ok(ai.post("/api/command", json={"texto": "Quero vender mais no inverno, Café Aurora"})); d = ok(ai.get(f"/api/projects/{r['projeto']['id']}")); k = [t["kind"] for t in d["lista"]]
    assert k == ["pesquisa_mercado", "roteiro", "video", "calendario", "consolidacao"] and d["planned_by"] == "ia"; assert d["lista"][1]["depends_on"] == [d["lista"][0]["id"]]; assert all(t["agente"] and t["revisor"] and t["due_at"] for t in d["lista"])
    run(); posts = ok(ai.get("/api/r/posts")); assert len(posts) == 6 and {p["status"] for p in posts} == {"rascunho"}
    q = ok(ai.post("/api/command", json={"texto": "Quantos clientes temos?"})); assert q["projeto"] is None and q["mensagem"]["source"] == "ia"


def test_revisao_pede_ajuste_e_agente_aprende_com_o_erro(ai):
    fake.MODE["reject"] = 1; t = ok(ai.post("/api/tasks", json={"titulo": "Texto da vitrine", "tipo": "textos"})); run(); t = ok(ai.get(f"/api/tasks/{t['id']}")); assert t["status"] == "concluida" and t["revisions"] == 1 and [r["verdict"] for r in t["revisoes"]] == ["ajustes", "aprovado"]
    m = ok(ai.get("/api/memory?q=publico")); assert {"individual", "departamento"} <= {x["scope"] for x in m}
    prompts = [c[1] for c in fake.CALLS if "AJUSTES PEDIDOS NA REVIS" in c[1] or "AJUSTES PEDIDOS" in c[1]]; assert prompts and "Falta p" in prompts[0]
    p = ok(ai.get(f"/api/agents/{t['agent_id']}"))["desempenho"]; assert p["concluidas"] == 1 and p["qualidade"] == 6.2 or p["qualidade"] == 6.3; assert p["precisao"] == 50.0 and p["retrabalho"] == 1


def test_impasse_vai_para_o_proprietario(ai):
    fake.MODE["reject"] = 9; t = ok(ai.post("/api/tasks", json={"titulo": "Texto difícil", "tipo": "textos"})); run(); assert ok(ai.get(f"/api/tasks/{t['id']}"))["status"] == "aprovacao"; a = ok(ai.get("/api/approvals"))[0]; assert a["kind"] == "revisao_impasse"
    fake.MODE["reject"] = 0; ok(ai.post(f"/api/approvals/{a['id']}", json={"aprovar": False, "nota": "Use um tom mais simples"})); run(); assert ok(ai.get(f"/api/tasks/{t['id']}"))["status"] == "concluida"


def test_promessa_de_resultado_e_barrada(ai):
    fake.MODE["llm"] = "promessa"; t = ok(ai.post("/api/tasks", json={"titulo": "Anúncio", "tipo": "textos"})); run(); t = ok(ai.get(f"/api/tasks/{t['id']}")); assert t["status"] == "aprovacao" and any(c["nome"].startswith("Sem promessa") and not c["ok"] for c in t["revisoes"][0]["checks"])


def test_temas_proibidos_da_marca(ai, cli):
    ok(ai.put(f"/api/clients/{cli}/brand", json={"forbidden_topics": "hipótese, política", "tone": "Próximo", "colors": "#8a4b22, azul"})); m = ok(ai.get(f"/api/clients/{cli}"))["marca"]; assert m["colors"] == ["#8A4B22"] and len(m["forbidden_topics"]) == 2
    t = ok(ai.post("/api/tasks", json={"titulo": "Texto da loja", "tipo": "textos", "cliente_id": cli})); run(); c = ok(ai.get(f"/api/tasks/{t['id']}"))["revisoes"][0]["checks"]; assert any("temas proibidos" in x["nome"] and not x["ok"] for x in c); assert any("Tom de voz: Pr" in x[1] or "Tom de voz" in x[1] for x in fake.CALLS)


def test_reuniao_com_discordancia(ai):
    m = ok(ai.post("/api/meetings", json={"tema": "Como aumentar a recompra de café?"})); run(); x = ok(ai.get("/api/meetings"))[0]; assert x["status"] == "encerrada" and x["decision"].startswith("Decisão"); ms = [k for k in ok(ai.get(f"/api/channels/{m['channel_id']}/messages")) if k["source"] == "ia"]; assert len(ms) == 5 and len({k["agent_id"] for k in ms}) == 5 and ms[1]["kind"] == "critica"
    assert any("recompra" in k["title"] for k in ok(ai.get("/api/memory?scope=coletiva")))


def test_reuniao_sem_ia_espera_e_retoma(ceo):
    ok(ceo.post("/api/meetings", json={"tema": "Qual o próximo passo?"})); run(); assert ok(ceo.get("/api/meetings"))[0]["status"] == "aguardando_ia"
    ok(ceo.post("/api/providers", json={"preset": "outro", "base_url": URL + "/v1", "model": "m", "chave": "k", "free_confirmed": True, "rpm": 100})); run(); assert ok(ceo.get("/api/meetings"))[0]["status"] == "encerrada"


def test_academia_exige_prova(ai):
    a = ok(ai.get("/api/state"))["agentes"][30]["id"]; ok(ai.post("/api/trainings", json={"agente_id": a, "habilidade": "legendas acessíveis"})); run(); t = ok(ai.get("/api/trainings"))[0]; assert t["status"] == "validado" and len(t["steps"]) == 12 and t["evaluator_id"] != a; assert any(s["origin"] == "treinamento" for s in ok(ai.get(f"/api/agents/{a}"))["habilidades"])
    fake.MODE["training"] = False; ok(ai.post("/api/trainings", json={"agente_id": a, "habilidade": "mágica"})); run(); t = ok(ai.get("/api/trainings"))[0]; assert t["status"] == "reprovado"; assert not any(s["name"] == "mágica" for s in ok(ai.get(f"/api/agents/{a}"))["habilidades"])


def test_conversa_com_funcionario(ai, ceo):
    r = ok(ai.post("/api/agents/5/talk", json={"texto": "O que você está fazendo?"})); assert r["source"] == "ia"


def test_memoria_isolada_por_cliente_e_agente(ceo, cli):
    from app import memory; from app.models import Agent
    with db() as s:
        a, b = s.get(Agent, 20), s.get(Agent, 60); memory.remember(s, "individual", "Segredo do torrador", "perfil de torra", agent=a); memory.remember(s, "departamento", "Receita do cliente", "torra média", unit=a.unit_slug, client_id=cli); memory.remember(s, "coletiva", "Torra e público", "geral"); s.commit()
        f = lambda ag, c=None: {m.title for m in memory.search(s, "torra torrador", ag, c, 10)}; assert f(a) == {"Segredo do torrador", "Torra e público"}; assert f(a, cli) == {"Segredo do torrador", "Receita do cliente", "Torra e público"}; assert f(b, cli) == {"Torra e público"}


# ---------- provedores ----------
def test_trava_de_custo_zero(ceo):
    assert ceo.post("/api/providers", json={"preset": "groq", "chave": "k"}).status_code == 400; assert "free" in ceo.post("/api/providers", json={"preset": "openrouter", "chave": "k", "model": "caro/modelo", "free_confirmed": True}).json()["detail"]
    assert ceo.post("/api/providers", json={"preset": "gemini", "chave": "k", "model": "gemini-3.1-pro-preview", "free_confirmed": True}).status_code == 400
    ok(ceo.put("/api/settings", json={"politica": {"orcamento_cents": 99999, "aprovacao_final": True}})); assert ok(ceo.get("/api/settings"))["politica"]["orcamento_cents"] == 0


def test_contingencia_entre_provedores_e_limite(ceo):
    P = lambda n, path, **k: ok(ceo.post("/api/providers", json={"preset": "outro", "name": n, "base_url": URL + path, "model": "m", "chave": "k", "free_confirmed": True, "rpm": 100, **k}))
    P("Esgotado", "/limite"); P("Fora do ar", "/quebrado"); P("Reserva", "/v1"); from app import providers; t, e = providers.chat("s", "oi"); assert t and e == "ia:outro/m"; x = {p["name"]: p for p in ok(ceo.get("/api/providers"))["provedores"]}; assert x["Esgotado"]["status"] == "limite" and x["Fora do ar"]["status"] == "erro" and x["Reserva"]["uso_24h"] == 1
    n = len(fake.CALLS); providers.chat("s", "oi"); assert len(fake.CALLS) == n + 1      # quem está em pausa não é chamado


def test_para_antes_do_limite_e_agenda_retomada(ceo):
    ok(ceo.post("/api/providers", json={"preset": "outro", "base_url": URL + "/v1", "model": "m", "chave": "k", "free_confirmed": True, "rpm": 100, "rpd": 10})); from app import providers
    for _ in range(9): providers.chat("s", "oi")
    with pytest.raises(providers.NoProvider) as e: providers.chat("s", "oi")
    assert e.value.code == "limite" and e.value.retry; t = ok(ceo.post("/api/tasks", json={"titulo": "Texto novo", "tipo": "textos"})); run(); t = ok(ceo.get(f"/api/tasks/{t['id']}")); assert t["status"] == "bloqueada" and t["blocked_code"] == "limite" and t["next_run_at"] < "2030"


def test_protocolo_gemini_e_imagem_cloudflare(ceo, cli):
    ok(ceo.post("/api/providers", json={"preset": "gemini", "base_url": URL + "/v1beta", "chave": "k", "free_confirmed": True, "rpm": 100})); from app import providers; t, e = providers.chat("s", "oi"); assert "pensando" not in t and e.startswith("ia:gemini"); assert fake.CALLS[-1][2].get("X-Goog-Api-Key", fake.CALLS[-1][2].get("x-goog-api-key")) == "k"
    ok(ceo.post("/api/providers", json={"preset": "cloudflare", "base_url": URL + "/cf/ai", "chave": "k", "free_confirmed": True, "rpm": 100})); t = ok(ceo.post("/api/tasks", json={"titulo": "Peça da semana", "tipo": "criativo", "cliente_id": cli})); run(); t = ok(ceo.get(f"/api/tasks/{t['id']}")); assert t["status"] == "concluida" and "flux" in t["output"] and t["arquivos"][0]["mime"] == "image/png"


# ---------- ferramentas reais sobre páginas e fontes ----------
def test_seo_prospeccao_concorrentes_e_palavras(ceo, cli):
    mk = lambda t, **k: ok(ceo.post("/api/tasks", json={"titulo": f"Tarefa {t}", "tipo": t, **k}))["id"]; ok(ceo.post("/api/r/competitors", json={"client_id": cli, "name": "Rival", "url": URL + "/site"}))
    ids = {"seo": mk("seo", cliente_id=cli), "palavras_chave": mk("palavras_chave", cliente_id=cli), "concorrentes": mk("concorrentes", cliente_id=cli), "prospeccao": mk("prospeccao", descricao="encontre cafeterias em Campinas"), "inovacao": mk("inovacao")}; run(); T = {k: ok(ceo.get(f"/api/tasks/{i}")) for k, i in ids.items()}; assert {k: v["status"] for k, v in T.items()} == {k: "concluida" for k in ids}, {k: v["blocked_reason"] for k, v in T.items()}
    assert "1 de 1 sem alt" in T["seo"]["output"] and "café especial" in T["palavras_chave"]["output"] and "nao ler" not in T["concorrentes"]["output"]; L = ok(ceo.get("/api/r/leads")); assert {l["company"] for l in L} == {"Café Central", "Grão Fino"}; c = next(l for l in L if l["company"] == "Café Central"); assert c["score"] == 100 and "openstreetmap" in c["source"]


def test_avaliacao_de_repositorio(ceo):
    g = ok(ceo.post("/api/repos", json={"repo": "https://github.com/a/b"})); assert g["risk"] == "baixo" and g["status"] == "avaliado"; m = ok(ceo.post("/api/repos", json={"repo": "mau/mau"})); assert m["risk"] == "alto" and m["status"] == "rejeitado" and m["report"]["riscos"]
    assert ceo.post(f"/api/repos/{g['id']}/status", json={"status": "validado"}).status_code == 400; ok(ceo.post(f"/api/repos/{g['id']}/status", json={"status": "testado", "evidencia": "rodou isolado"})); ok(ceo.post(f"/api/repos/{g['id']}/status", json={"status": "validado"}))


# ---------- redes, crescimento, experimentos ----------
def acc(c, cli, plat="instagram"): return ok(c.post("/api/accounts", json={"cliente_id": cli, "plataforma": plat, "perfil": "@aurora"}))["id"]


def test_conta_so_aparece_conectada_quando_esta(ceo, cli):
    a = acc(ceo, cli); assert ok(ceo.get("/api/accounts"))[0]["status"] == "aguardando"; assert ok(ceo.post(f"/api/accounts/{a}/connect", json={"token": "token-ruim"}))["status"] == "erro"; x = ok(ceo.post(f"/api/accounts/{a}/connect", json={"token": "token-bom"})); assert x["status"] == "conectada" and x["estatisticas"]["seguidores"] == 2500 and x["estatisticas"]["fonte"] == "api"


def test_publicacao_exige_aprovacao_e_guarda_comprovante(ceo, cli):
    a = acc(ceo, cli); ok(ceo.post(f"/api/accounts/{a}/connect", json={"token": "token-bom"})); from PIL import Image; o = io.BytesIO(); Image.new("RGB", (50, 50)).save(o, "PNG"); f = ok(ceo.post(f"/api/files?client_id={cli}", files={"arquivo": ("a.png", o.getvalue(), "image/png")}))
    p = ok(ceo.post("/api/r/posts", json={"client_id": cli, "account_id": a, "caption": "Torra nova", "file_id": f["id"]})); assert ceo.post(f"/api/posts/{p['id']}/publicar", json={}).status_code == 400; ok(ceo.post(f"/api/posts/{p['id']}/aprovar", json={})); e = ok(ceo.patch(f"/api/r/posts/{p['id']}", json={"caption": "Torra nova hoje"})); assert e["status"] == "rascunho"; ok(ceo.post(f"/api/posts/{p['id']}/aprovar", json={}))
    x = ok(ceo.post(f"/api/posts/{p['id']}/publicar", json={})); assert x["status"] == "publicado" and x["external_id"] == "1789" and x["url"]; assert ceo.post(f"/api/posts/{p['id']}/publicar", json={}).status_code == 400
    b = json.loads(next(c[1] for c in fake.CALLS if c[0].endswith("/178/media") and c[1].startswith("{"))); r = ceo.get(b["image_url"].replace("https://lenix.example", "")); assert r.headers["content-type"] == "image/jpeg"; assert ceo.get("/midia/adivinhando-um-token-qualquer/imagem.jpg").status_code == 404


def test_agenda_publica_no_horario_ou_avisa(ceo, cli):
    a = acc(ceo, cli, "tiktok"); p = ok(ceo.post("/api/r/posts", json={"client_id": cli, "account_id": a, "caption": "x", "scheduled_at": "2020-01-01T10:00:00Z"})); from app import autonomy; from app.models import Post
    with db() as s: s.get(Post, p["id"]).status = "programado"; s.commit(); autonomy.run_scheduled(s); s.commit(); assert s.get(Post, p["id"]).status == "erro" and "manual" in s.get(Post, p["id"]).error


def test_comentarios_classificados_e_resposta_so_com_aprovacao(ai, cli):
    a = acc(ai, cli); ok(ai.post(f"/api/accounts/{a}/connect", json={"token": "token-bom"})); assert ok(ai.post(f"/api/accounts/{a}/comments"))["novos"] == 2; assert ok(ai.post(f"/api/accounts/{a}/comments"))["novos"] == 0; I = ok(ai.get("/api/interactions")); assert {i["category"] for i in I} == {"reclamacao", "interesse"}
    ok(ai.post("/api/tasks", json={"titulo": "Responder comentários", "tipo": "comunidade", "cliente_id": cli})); run(); i = ok(ai.get("/api/interactions"))[0]; assert i["status"] == "aprovacao" and i["reply"]; assert ai.patch(f"/api/interactions/{i['id']}", json={"acao": "enviar"}).status_code == 400; ok(ai.patch(f"/api/interactions/{i['id']}", json={"acao": "aprovar"})); assert ok(ai.patch(f"/api/interactions/{i['id']}", json={"acao": "enviar"}))["status"] == "respondida"


def test_crescimento_projecao_e_marcos(ceo, cli):
    a = acc(ceo, cli); txt = "dia;seguidores;alcance;curtidas\n" + "\n".join(f"{(date.today() - timedelta(days=20 - i)):%d/%m/%Y};{900 + i * 12 + (i % 3) * 4};{1000 + i};{50 + i}" for i in range(20)) + "\nruim;x;1;1"; r = ok(ceo.post(f"/api/accounts/{a}/metrics/csv", files={"arquivo": ("m.csv", txt.encode(), "text/csv")})); assert r == {"importadas": 20, "linhas_com_erro": [22]}
    g = ok(ceo.get("/api/growth"))[0]; assert g["alvo"] == 1_000_000 and g["proximo_marco"] == 5000 and g["projecao_marco"]["ok"] and g["projecao_marco"]["otimista"] <= g["projecao_marco"]["central"] <= g["projecao_marco"]["conservador"]; assert g["projecao_alvo"]["central"] is None      # nesse ritmo, mais de 10 anos: o sistema não finge
    assert g["meta"]["reached"][-1]["marco"] == 1000; assert ceo.post(f"/api/accounts/{a}/metrics", json={"dia": str(date.today() + timedelta(days=3)), "followers": 1}).status_code == 400


def test_experimento_so_conclui_com_evidencia(ceo, cli):
    e = ok(ceo.post("/api/r/experiments", json={"client_id": cli, "title": "Gancho", "metric": "retention", "variants": [{"name": "A", "idea": "p"}, {"name": "B", "idea": "q"}]})); from app.models import Post

    def add(v, xs):
        with db() as s:
            for x in xs: s.add(Post(client_id=cli, caption="c", experiment_id=e["id"], variant=v, status="publicado", url="http://x", metrics={"retention": x}))
            s.commit()
    res = lambda: ok(ceo.get("/api/r/experiments"))[0]["resultado"]
    add("A", [60, 62]); add("B", [40]); assert not res()["conclusivo"] and "3 publicações" in res()["motivo"]; add("B", [61, 63]); add("A", [58]); assert not res()["conclusivo"]; add("A", [70, 71, 72, 73, 74, 75]); add("B", [30, 31, 32, 33, 34, 35]); assert res()["conclusivo"] and res()["vencedora"] == "A"
    from app import autonomy; autonomy.cycle(force=True); assert any("comprovado" in m["title"].lower() for m in ok(ceo.get("/api/memory")))


def test_simulador(ceo):
    o = lambda n, p: {"nome": n, "posts_semana": p, "views_por_post": [500, 1500, 6000], "conversao_pct": [.1, .3, .8], "horas_por_post": [1, 2, 3]}; r = ok(ceo.post("/api/simulations", json={"pergunta": "Mais vídeos?", "opcoes": [o("3", [2, 3, 4]), o("10", [8, 10, 12])]}))["results"]; assert r["maior_resultado"] == "10" and r["menos_recursos"] == "3" and "estimativa" in r["aviso"]; assert ceo.post("/api/simulations", json={"pergunta": "Mais?", "opcoes": [o("x", [5, 3, 1])]}).status_code == 400


# ---------- comercial, finanças, relatórios ----------
def test_crm_vira_cliente(ceo):
    l = ok(ceo.post("/api/r/leads", json={"company": "Grão Fino", "segment": "cafeteria", "value_cents": 150000})); ok(ceo.post(f"/api/leads/{l['id']}/activities", json={"texto": "Ligação feita"})); x = ok(ceo.patch(f"/api/r/leads/{l['id']}", json={"stage": "ganho"})); assert x["client_id"]; assert len(ok(ceo.get(f"/api/leads/{l['id']}/activities"))) == 2; assert ceo.patch(f"/api/r/leads/{l['id']}", json={"stage": "inventado"}).status_code == 400


def test_financeiro_separa_real_de_previsto(ceo):
    f = {"kind": "receita", "description": "Mensalidade", "amount_cents": 50000, "date": str(date.today())}; assert ceo.post("/api/r/finance", json={**f, "nature": "real"}).status_code == 400; ok(ceo.post("/api/r/finance", json={**f, "nature": "real", "evidence": "NF 12"})); ok(ceo.post("/api/r/finance", json={**f, "nature": "previsto", "amount_cents": 90000})); s = ok(ceo.get("/api/finance/summary")); assert s["receita"] == {"real": 50000, "previsto": 90000, "estimado": 0} and s["resultado_real"] == 50000
    ok(ceo.post("/api/r/finance", json={**f, "kind": "despesa", "nature": "real", "evidence": "recibo"})); ok(ceo.post("/api/audit/run")); assert any("orçamento de R$ 0,00" in a["title"] for a in ok(ceo.get("/api/audit"))["achados"])


def test_relatorios_refletem_o_banco(ai, cli):
    e = ok(ai.post("/api/reports", json={"tipo": "executivo"})); assert e["body"]["feito"] == [] and e["body"]["resultados"]["nota_media"] is None; ok(ai.post("/api/tasks", json={"titulo": "Texto A", "tipo": "textos", "cliente_id": cli})); run(); e = ok(ai.post("/api/reports", json={"tipo": "executivo"})); assert [t["titulo"] for t in e["body"]["feito"]] == ["Texto A"] and e["body"]["resultados"]["nota_media"] == 8.5 and "Texto A" in e["texto"]
    for t in ("diario", "etapa", "erros", "desempenho", "financeiro"): ok(ai.post("/api/reports", json={"tipo": t}))
    ok(ai.post("/api/reports", json={"tipo": "departamento", "unidade": "copy"})); ok(ai.post("/api/reports", json={"tipo": "cliente", "cliente_id": cli}))


def test_perguntas_respondidas_sem_ia(ceo, cli):
    for q in ("Quais departamentos estão com dificuldades?", "Quantos clientes temos?", "Qual a receita do mês?", "faça algo aleatório"): r = ok(ceo.post("/api/command", json={"texto": q})); assert r["projeto"] is None and r["mensagem"]["body"]


# ---------- auditoria e evolução ----------
def test_tarefa_nao_conclui_sem_revisao(ceo):
    from app import engine; from app.models import Task
    with db() as s:
        t = engine.create_task(s, "Forjada", "textos"); s.commit()
        with pytest.raises(RuntimeError): engine.finish(s, t)
        t.status = "concluida"; s.commit()
    assert ok(ceo.post("/api/audit/run"))["novos"] == 1 and ok(ceo.post("/api/audit/run"))["novos"] == 0; f = ok(ceo.get("/api/audit"))["achados"][0]; assert f["severity"] == "alta"; assert ceo.post(f"/api/audit/{f['id']}", json={"resposta": ""}).status_code == 400; assert ok(ceo.post(f"/api/audit/{f['id']}", json={"resposta": "Revisada", "encerrar": True}))["status"] == "encerrado"


def test_sobrecarga_gera_proposta_contrata_e_reverte(ceo):
    from app import autonomy, engine
    with db() as s:
        for i in range(17): engine.create_task(s, f"SEO {i}", "seo")
        s.commit(); assert autonomy.evolve(s) == 1; assert autonomy.evolve(s) == 0; s.commit()
    a = ok(ceo.get("/api/approvals"))[0]; assert a["kind"] == "proposta_interna" and len(a["proposta"]["checklist"]) == 8; ok(ceo.post(f"/api/approvals/{a['id']}", json={"aprovar": True})); assert len(ok(ceo.get("/api/state"))["agentes"]) == 77; p = ok(ceo.get("/api/proposals"))[0]; assert p["status"] == "executada"; ok(ceo.post(f"/api/proposals/{p['id']}/revert")); assert len(ok(ceo.get("/api/state"))["agentes"]) == 76


def test_novo_departamento_aprovado(ceo):
    ok(ceo.post("/api/proposals", json={"tipo": "departamento", "titulo": "Criar área de eventos", "motivo": "Clientes pedem eventos", "dados": {"nome": "Eventos", "andar": 6, "missao": "Produzir eventos"}})); a = ok(ceo.get("/api/approvals"))[0]; ok(ceo.post(f"/api/approvals/{a['id']}", json={"aprovar": True})); assert any(u["slug"] == "eventos" for u in ok(ceo.get("/api/state"))["unidades"])


def test_cobranca_de_prazo_e_relatorio_do_dia_anterior(ceo):
    from app import autonomy, engine, ops; from app.db import now; from app.models import TaskEvent
    with db() as s:
        t = engine.create_task(s, "Atrasada", "seo", due_at=now() - timedelta(days=1)); s.commit()
        for e in s.query(TaskEvent): e.at = now() - timedelta(days=1)
        s.commit()
    d = autonomy.cycle(force=True); assert d["prazos"] == 1 and d["relatorio"] == 1 and "registros" in d["backup"]; assert "relatorio" not in autonomy.cycle(force=True); assert ok(ceo.get(f"/api/tasks/{t.id}"))["priority"] == 1; assert ok(ceo.get("/api/reports"))[0]["title"].endswith(f"{ops.local_today() - timedelta(days=1):%d/%m/%Y}")


# ---------- portal ----------
def portal_user(new, ceo, email="dona@aurora.com", nome="Café Aurora"):
    c = new(); ok(c.post("/api/register", json={"nome": "Dona Ana", "email": email, "senha": "senha-forte-2", "empresa": nome, "segmento": "cafeteria"})); return c


def test_portal_isolado_e_com_ativacao(ai, new):
    a = portal_user(new, ai); assert a.post("/api/portal/requests", json={"tipo": "redes", "texto": "Quero posts para o mês"}).status_code == 403; ap = ok(ai.get("/api/approvals"))[0]; ok(ai.post(f"/api/approvals/{ap['id']}", json={"aprovar": True})); ok(a.post("/api/portal/requests", json={"tipo": "identidade visual", "texto": "Quero uma identidade visual nova"}))
    ap = ok(ai.get("/api/approvals"))[0]; assert ap["kind"] == "pedido_cliente"; ok(ai.post(f"/api/approvals/{ap['id']}", json={"aprovar": True})); run(); pid = ok(a.get("/api/portal"))["projetos"][0]["id"]; x = ok(a.get(f"/api/portal/projects/{pid}")); assert x["entrega"] == "" and x["arquivos"]
    b = portal_user(new, ai, "leo@rival.com", "Rival"); ok(ai.post(f"/api/approvals/{ok(ai.get('/api/approvals'))[0]['id']}", json={"aprovar": True})); assert b.get(f"/api/portal/projects/{pid}").status_code == 404; assert b.get(f"/api/file/{x['arquivos'][0]['id']}").status_code == 404; assert ok(b.get("/api/portal"))["projetos"] == [] and ok(b.get("/api/portal"))["arquivos"] == []
    for path in ("/api/state", "/api/r/clients", "/api/providers", "/api/system", "/api/system/backup/full"): assert a.get(path).status_code == 403


def test_cliente_aprova_ou_pede_ajuste_no_conteudo(ai, new):
    a = portal_user(new, ai); ok(ai.post(f"/api/approvals/{ok(ai.get('/api/approvals'))[0]['id']}", json={"aprovar": True})); cid = ok(a.get("/api/me"))["client_id"]; p = ok(ai.post("/api/r/posts", json={"client_id": cid, "caption": "Olá"})); ok(ai.post(f"/api/posts/{p['id']}/enviar-aprovacao", json={"cliente": True})); w = ok(a.get("/api/portal"))["aprovacoes"][0]; assert ai.post(f"/api/approvals/{w['id']}", json={"aprovar": True}).status_code == 403; assert a.post(f"/api/portal/approvals/{w['id']}", json={"aprovar": False}).status_code == 400; ok(a.post(f"/api/portal/approvals/{w['id']}", json={"aprovar": False, "nota": "Troque a foto"})); assert ok(ai.get("/api/r/posts"))[0]["status"] == "recusado"


def test_upload_valida_conteudo(ceo, cli):
    assert ceo.post("/api/files", files={"arquivo": ("x.png", b"<script>alert(1)</script>", "image/png")}).status_code == 400; assert ceo.post("/api/files", files={"arquivo": ("x.html", b"<html>", "text/html")}).status_code == 400


# ---------- recuperação ----------
def test_persistencia_e_recuperacao_apos_queda(ceo, cli):
    from app import main; from app.db import now; from app.models import Agent, Task
    t = ok(ceo.post("/api/tasks", json={"titulo": "Interrompida", "tipo": "seo", "cliente_id": cli}))
    with db() as s: x = s.get(Task, t["id"]); x.status, x.lease_until = "executando", now() + timedelta(minutes=10); s.get(Agent, x.agent_id).status = "trabalhando"; s.commit()
    main.init(); assert {a["estado"] for a in ok(ceo.get("/api/state"))["agentes"]} == {"livre", "fila"}; run(); assert ok(ceo.get(f"/api/tasks/{t['id']}"))["status"] == "concluida"


def test_erro_inesperado_e_registrado_e_tarefa_falha_com_aviso(ai, monkeypatch):
    from app import kinds; from app.db import now; from app.models import Task
    monkeypatch.setattr(kinds.K["textos"], "gather", (lambda c: 1 / 0,)); t = ok(ai.post("/api/tasks", json={"titulo": "Vai quebrar", "tipo": "textos"}))
    for _ in range(4):
        run()
        with db() as s: s.get(Task, t["id"]).next_run_at = now(); s.commit()
    assert ok(ai.get(f"/api/tasks/{t['id']}"))["status"] == "falhou"; e = ok(ai.get("/api/system"))["erros"][0]; assert e["count"] == 4 and "ZeroDivisionError" in e["message"]; assert any("falhou" in n["title"] for n in ok(ai.get("/api/notifications")))


def test_duas_filas_nao_executam_a_mesma_tarefa(ceo, cli):
    for i in range(6): ok(ceo.post("/api/tasks", json={"titulo": f"Paralela {i}", "tipo": "seo", "cliente_id": cli}))
    from app import engine; th = [threading.Thread(target=lambda: [engine.run_task() for _ in range(8)]) for _ in range(3)]; [t.start() for t in th]; [t.join() for t in th]; run()
    with db() as s:
        from app.models import TaskEvent; assert s.query(TaskEvent).filter_by(type="inicio").count() == 6


def test_backup_restaura_e_detecta_corrupcao(ai, cli):
    ok(ai.post("/api/tasks", json={"titulo": "Marca nova", "tipo": "marca", "cliente_id": cli})); run(); raw = ai.get("/api/system/backup/full").content; n = len(ok(ai.get("/api/files"))); assert n == 3; ok(ai.patch(f"/api/r/clients/{cli}", json={"name": "Alterado"})); bad_ = bytearray(raw); bad_[len(raw) // 2] ^= 255
    assert ai.post("/api/system/restore?confirmar=RESTAURAR", files={"arquivo": ("b", bytes(bad_), "application/gzip")}).status_code == 400; assert ai.post("/api/system/restore", files={"arquivo": ("b", raw, "application/gzip")}).status_code == 400; r = ok(ai.post("/api/system/restore?confirmar=RESTAURAR", files={"arquivo": ("b", raw, "application/gzip")})); assert r["registros"] >= 300; assert ai.get("/api/me").status_code == 401
    ok(ai.post("/api/login", json={"email": "ceo@lenix.com", "senha": "senha-forte-1"})); assert ok(ai.get(f"/api/clients/{cli}"))["name"] == "Café Aurora" and len(ok(ai.get("/api/files"))) == n; ok(ai.post("/api/r/clients", json={"name": "Depois do backup"})); assert ok(ai.post("/api/command", json={"texto": "Quantos clientes temos?"}))
    b = ok(ai.post("/api/system/backup")); lite = ai.get(f"/api/system/backup/{b['id']}").content; ok(ai.post("/api/system/restore?confirmar=RESTAURAR", files={"arquivo": ("b", lite, "application/gzip")})); ok(ai.post("/api/login", json={"email": "ceo@lenix.com", "senha": "senha-forte-1"})); f = ok(ai.get("/api/files")); assert len(f) == n and all(x["client_id"] == cli for x in f)


def test_gatilho_externo(ceo, new, cli):
    ok(ceo.post("/api/tasks", json={"titulo": "Pelo gatilho", "tipo": "seo", "cliente_id": cli})); c = new(); assert c.post("/api/cron/tick").status_code == 403; r = ok(c.post("/api/cron/tick", headers={"authorization": "Bearer tok"})); assert r["passos"] >= 2


# ---------- clipes gerados fora da LENIX ----------
def make_clip(path, color, sec, audio=True, size="640x360"):
    import subprocess
    a = ["-f", "lavfi", "-i", f"sine=frequency=440:duration={sec}"] if audio else []
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", f"color={color}:s={size}:d={sec}:r=24", *a, "-c:v", "libx264", "-pix_fmt", "yuv420p", "-shortest", str(path)], check=True); return path.read_bytes()


def test_video_com_clipes_enviados(ceo, cli, tmp_path, new):
    import subprocess
    t = ok(ceo.post("/api/tasks", json={"titulo": "Comercial", "tipo": "video", "cliente_id": cli, "params": {"cenas": [{"titulo": "A", "fala": "Primeira cena.", "texto": "a"}, {"titulo": "B", "fala": "Segunda cena.", "texto": "b"}, {"titulo": "C", "fala": "Terceira cena, com uma fala um pouco mais longa que o clipe.", "texto": "c"}]}})); run(); u = f"/api/tasks/{t['id']}"; assert len(ok(ceo.get(u))["cenas"]) == 3
    up = lambda n, b, m="video/mp4": ceo.post(f"{u}/clips/{n}", files={"arquivo": ("x.mp4", b, m)}); red, blue = make_clip(tmp_path / "r.mp4", "red", 4), make_clip(tmp_path / "b.mp4", "blue", 2, False, "360x640")
    assert up(9, red).status_code == 400 and up(0, b"falso" * 9).status_code == 400 and up(0, red, "image/png").status_code == 400; ok(up(0, blue)); ok(up(0, red)); ok(up(2, blue)); assert ok(ceo.post(f"{u}/mount", json={}))["status"] == "fila"; run(); d = ok(ceo.get(u)); assert d["status"] == "concluida", d
    names = [f["name"] for f in d["arquivos"]]; assert sorted(names) == ["Clipe da cena 1.mp4", "Clipe da cena 3.mp4", "Legendas Café Aurora.srt", "Vídeo Café Aurora.mp4"]; assert "2 com clipe" in d["output"]
    v = tmp_path / "v.mp4"; v.write_bytes(ceo.get(f"/api/file/{next(f['id'] for f in d['arquivos'] if f['name'].startswith('Vídeo'))}").content); from app import media; i = media.probe(v); assert i["largura"] == 720 and i["altura"] == 1280 and i["audio"] and 8 < i["duracao"] < 16
    px = lambda at: subprocess.run(["ffmpeg", "-v", "error", "-ss", str(at), "-i", str(v), "-frames:v", "1", "-vf", "crop=20:20:350:300,scale=1:1", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], capture_output=True).stdout; a, b = px(2), px(i["duracao"] - .5); assert a[0] > 200 and a[2] < 60 and b[2] > 200 and b[0] < 60
    ok(ceo.delete(f"{u}/clips/0")); assert list(ok(ceo.get(u))["clipes"]) == ["2"]


def test_modo_pagina():
    """A LENIX inteira roda como no navegador: sem threads, sem internet e com a IA vinda da página do Claude."""
    import subprocess, sys, os
    r = subprocess.run([sys.executable, os.path.join(os.path.dirname(__file__), "navegador.py")], capture_output=True, text=True, timeout=600, env={k: v for k, v in os.environ.items() if not k.startswith(("LENIX_", "DATABASE_URL"))})
    assert r.returncode == 0 and "modo página ok" in r.stdout, r.stderr[-3000:]


def test_publicacao_automatica_apos_revisao(ceo, cli, tmp_path):
    cenas = {"cenas": [{"titulo": "A", "fala": "Primeira cena.", "texto": "a"}]}
    t = ok(ceo.post("/api/tasks", json={"titulo": "Reels sem autorização", "tipo": "video", "cliente_id": cli, "params": cenas})); run(); assert ok(ceo.get("/api/r/posts")) == []        # desligada: nada sai
    a = acc(ceo, cli); ok(ceo.post(f"/api/accounts/{a}/connect", json={"token": "token-bom"})); ok(ceo.put("/api/settings", json={"politica": {"publicar_apos_revisao": True}}))
    t = ok(ceo.post("/api/tasks", json={"titulo": "Reels da torra", "tipo": "video", "cliente_id": cli, "params": cenas})); run()
    p = ok(ceo.get("/api/r/posts")); assert len(p) == 1 and p[0]["status"] == "programado" and p[0]["format"] == "reels"
    from app import autonomy
    with db() as s: autonomy.run_scheduled(s); s.commit()
    p = ok(ceo.get("/api/r/posts"))[0]; assert p["status"] == "publicado" and p["external_id"] == "1789"; assert '"media_type":"REELS"' in next(c[1] for c in fake.CALLS if c[0].endswith("/178/media") and c[1].startswith("{"))
    ok(ceo.post(f"/api/tasks/{t['id']}/mount", json={})); run(); assert len(ok(ceo.get("/api/r/posts"))) == 1          # remontar não posta de novo


def test_conectar_instagram_pelo_login_oficial(ceo, cli):
    from urllib.parse import urlparse, parse_qs
    from datetime import timedelta
    assert ok(ceo.get("/api/instagram"))["configurado"] is False
    assert ceo.post("/api/instagram/conectar", json={"cliente_id": cli}).status_code == 400            # sem o app cadastrado, explica em vez de quebrar
    assert ceo.put("/api/instagram", json={"app_id": "abc"}).status_code == 400
    st = ok(ceo.put("/api/instagram", json={"app_id": "1234567890", "segredo": "segredo-do-app"})); assert st["pronto"] and st["endereco_retorno"] == "https://lenix.example/api/instagram/retorno"
    assert "segredo-do-app" not in json.dumps(ok(ceo.get("/api/instagram")))
    u = urlparse(ok(ceo.post("/api/instagram/conectar", json={"cliente_id": cli}))["url"]); q = parse_qs(u.query)
    assert u.netloc == "www.instagram.com" and u.path == "/oauth/authorize" and q["client_id"] == ["1234567890"] and q["redirect_uri"] == [st["endereco_retorno"]] and "instagram_business_content_publish" in q["scope"][0]
    r = ceo.get("/api/instagram/retorno", params={"code": "abc#_", "state": q["state"][0]}, follow_redirects=False); assert r.status_code == 303 and "instagram=ok" in r.headers["location"]
    troca = next(c for c in fake.CALLS if c[0] == "/igapi/oauth/access_token"); assert "code=abc&" in troca[1] + "&" and "grant_type=authorization_code" in troca[1]
    a = next(x for x in ok(ceo.get("/api/accounts")) if x["handle"] == "aurora"); assert a["status"] == "conectada" and a["tem_token"] and a["estatisticas"]["seguidores"] == 2500
    with db() as s:
        from app.models import Account
        x = s.get(Account, a["id"]); assert x.external_id == "178" and timedelta(days=59) < x.token_expires_at - now_() < timedelta(days=61) and "bom-longo" not in x.token_enc
    r = ceo.get("/api/instagram/retorno", params={"code": "abc", "state": q["state"][0]}, follow_redirects=False); assert "instagram=erro" in r.headers["location"] and "expirou" in unquote(r.headers["location"])   # o mesmo pedido não vale duas vezes
    q2 = parse_qs(urlparse(ok(ceo.post("/api/instagram/conectar", json={"cliente_id": cli, "conta_id": a["id"]}))["url"]).query)
    r = ceo.get("/api/instagram/retorno", params={"error": "access_denied", "error_reason": "user_denied", "state": q2["state"][0]}, follow_redirects=False); assert "cancelou" in unquote(r.headers["location"])
    assert len([x for x in ok(ceo.get("/api/accounts")) if x["handle"] == "aurora"]) == 1
    from app import instagram, security
    with db() as s:
        x = s.get(Account, a["id"]); x.token_expires_at = now_() + timedelta(days=5); s.commit(); assert instagram.refresh_all(s) == 1; s.commit()
        assert security.decrypt(x.token_enc) == "bom-renovado" and x.token_expires_at > now_() + timedelta(days=59)


def test_conectar_instagram_pelo_login_unificado_da_meta(ceo, cli):
    from urllib.parse import urlparse, parse_qs
    assert ceo.put("/api/instagram", json={"app_id": "1234567890", "segredo": "segredo-do-app", "config_id": "abc"}).status_code == 400
    st = ok(ceo.put("/api/instagram", json={"app_id": "1234567890", "segredo": "segredo-do-app", "config_id": "9988776655"})); assert st["modo"] == "meta" and st["pronto"]
    u = urlparse(ok(ceo.post("/api/instagram/conectar", json={"cliente_id": cli}))["url"]); q = parse_qs(u.query)
    assert u.netloc == "www.facebook.com" and u.path.endswith("/dialog/oauth") and q["config_id"] == ["9988776655"] and q["client_id"] == ["1234567890"] and "scope" not in q
    r = ceo.get("/api/instagram/retorno", params={"code": "meta1", "state": q["state"][0]}, follow_redirects=False); assert "instagram=ok" in r.headers["location"], unquote(r.headers["location"])
    a = next(x for x in ok(ceo.get("/api/accounts")) if x["handle"] == "aurora" and x["external_id"] == "17841")
    assert a["status"] == "conectada" and a["login"] == "meta" and a["estatisticas"]["seguidores"] == 2600
    from app import instagram
    with db() as s: assert instagram.refresh_all(s) == 0                         # token do sistema não vence: nada a renovar
    p = ok(ceo.post("/api/r/posts", json={"account_id": a["id"], "caption": "Teste", "format": "feed", "status": "aprovado"})) if False else None
    q2 = parse_qs(urlparse(ok(ceo.post("/api/instagram/conectar", json={"cliente_id": cli}))["url"]).query)
    r = ceo.get("/api/instagram/retorno", params={"code": "errado", "state": q2["state"][0]}, follow_redirects=False); assert "instagram=erro" in r.headers["location"]


def test_skills_do_github_instaladas_automaticamente_com_seguranca(ai, new):
    ceo = ai
    r = ok(ceo.post("/api/skills/instalar", json={"repo": "https://github.com/sk/skills"}))
    assert r["status"] == "instalado" and r["report"]["codigo_executado"] is False
    res = {x["arquivo"]: x["resultado"] for x in r["report"]["instalacao"]}
    assert res["skills/hack/SKILL.md"].startswith("bloqueado") and "recusado pelo auditor" in res["skills/bolo/SKILL.md"] and "instalada" in res["skills/ganchos/SKILL.md"]
    ks = ok(ceo.get("/api/skills")); assert len(ks) == 1 and ks[0]["title"] == "Ganchos para Reels" and ks[0]["units"] == ["redes", "copy"] and "content" not in ks[0]
    # funcionário de redes recebe a skill no contexto da tarefa
    from app import engine, skills
    from app.models import Agent
    with db() as s:
        a = s.query(Agent).filter_by(unit_slug="redes").first(); b = s.query(Agent).filter_by(unit_slug="tecnologia").first()
        assert [x.title for x in skills.relevant(s, a, "roteiro de reels com gancho")] == ["Ganchos para Reels"]
        assert skills.relevant(s, b, "roteiro de reels com gancho") == []          # outra área não recebe
    ok(ceo.post(f"/api/skills/{ks[0]['id']}/ativa", json={"ativa": False}))
    with db() as s: assert skills.relevant(s, a, "reels gancho") == []
    assert ok(ceo.post("/api/skills/instalar", json={"repo": "mau/mau"}))["status"] == "rejeitado"   # sem licença livre: nada baixado
    with db() as s:                                         # a rotina diária procura e instala sozinha
        from app.models import SkillRepo
        assert skills.discover(s) == {"repositorio": "a/b", "situacao": "avaliado"}; s.commit()
