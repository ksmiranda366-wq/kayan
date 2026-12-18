"""Estrutura da LENIX: 12 andares, núcleos especiais, conselho e funcionários.
Cada cargo tem tipos de tarefa próprios; a governança deriva as ferramentas permitidas deles."""

UNITS = [
 # slug, nome, andar, tipo, missão
 ("presidencia", "Presidência e Diretoria", 12, "departamento", "Transformar os objetivos do proprietário em projetos, distribuir recursos e responder pelos resultados."),
 ("estrategia", "Inteligência Estratégica", 11, "departamento", "Pesquisar mercados, nichos e oportunidades e definir posicionamento."),
 ("dados", "Dados e Inteligência de Mercado", 10, "departamento", "Medir desempenho, encontrar padrões e separar fato de estimativa."),
 ("branding", "Branding e Identidade Visual", 9, "departamento", "Criar marcas, direção de arte e peças visuais coerentes."),
 ("audiovisual", "Produção Audiovisual", 8, "departamento", "Roteirizar, narrar, legendar, montar e renderizar vídeos."),
 ("redes", "Redes Sociais", 7, "departamento", "Administrar perfis, calendários e publicações dos clientes."),
 ("copy", "Copywriting e Comunicação", 6, "departamento", "Escrever textos, legendas, narrativas e campanhas."),
 ("trafego", "Tráfego Pago", 5, "departamento", "Planejar e analisar anúncios sem realizar gastos."),
 ("seo", "SEO e Crescimento Orgânico", 4, "departamento", "Auditar sites e ampliar a aquisição orgânica."),
 ("comercial", "Comercial e Relacionamento", 3, "departamento", "Encontrar, atender e reter clientes."),
 ("projetos", "Gestão de Projetos e Qualidade", 2, "departamento", "Garantir prazo, requisitos e revisão de toda entrega."),
 ("tecnologia", "Tecnologia, Automação e Segurança", 1, "departamento", "Manter a infraestrutura, as integrações, os backups e a segurança."),
 ("auditoria", "Conselho de Auditoria", 12, "conselho", "Questionar decisões, riscos e resultados com independência da diretoria."),
 ("crescimento", "Million Growth Engine", 12, "especial", "Perseguir 1.000.000 de seguidores por conta, com crescimento real."),
 ("negocios", "Novos Negócios", 11, "especial", "Identificar e avaliar novos produtos, serviços e empresas."),
 ("concorrencia", "Inteligência de Concorrência", 10, "especial", "Acompanhar conteúdos públicos e movimentos dos concorrentes."),
 ("viral", "Laboratório de Viralização", 8, "especial", "Estudar conteúdos de alto alcance e desenvolver formatos."),
 ("experimentos", "Experimentação de Conteúdo", 7, "especial", "Testar formatos e registrar o que os dados comprovam."),
 ("comunidade", "Central de Comunidade", 7, "especial", "Atender seguidores e fortalecer comunidades."),
 ("distribuicao", "Inteligência de Distribuição", 4, "especial", "Ampliar legitimamente o alcance dos conteúdos."),
 ("academia", "Academia de Inteligência", 2, "especial", "Capacitar funcionários e comprovar cada aprendizado."),
 ("inovacao", "Laboratório de Inovação", 1, "especial", "Pesquisar ferramentas, modelos e tecnologias gratuitas."),
]

# tipo de tarefa -> ferramentas que ela exige
KIND_TOOLS = {
 "pesquisa_mercado": ["noticias", "enciclopedia", "ler_site"], "tendencias": ["noticias", "youtube_publico"],
 "concorrentes": ["ler_site", "youtube_publico", "concorrentes"], "posicionamento": ["ler_site"], "oportunidades": ["noticias", "buscar_empresas"],
 "analise_dados": ["metricas"], "marca": ["gerar_marca", "arquivos"], "criativo": ["gerar_imagem", "arquivos"],
 "roteiro": [], "video": ["gerar_video", "narracao", "legendas", "arquivos"], "calendario": ["calendario"], "textos": [],
 "anuncios": ["anuncios"], "seo": ["auditoria_seo", "ler_site"], "palavras_chave": ["ler_site"],
 "prospeccao": ["buscar_empresas", "crm"], "proposta": ["crm", "arquivos"], "retencao": ["crm", "metricas"],
 "consolidacao": ["arquivos"], "relatorio": ["relatorios", "metricas"], "diagnostico": ["relatorios"],
 "tecnologia": ["github", "erros"], "crescimento": ["metricas", "metas"], "viral": ["youtube_publico", "noticias"],
 "experimento": ["metricas", "experimentos"], "comunidade": ["interacoes"], "distribuicao": ["buscar_empresas", "noticias"],
 "negocios": ["noticias", "enciclopedia"], "inovacao": ["github", "noticias"], "geral": [], "reuniao": [],
}
COMMON = ["memoria", "mensagens"]

# unidade: [(nome, cargo, diretor?, [especialidades], [tipos], estilo)]
A = {
"presidencia": [
 ("Helena Duarte", "Diretora Executiva de IA", 1, ["planejamento executivo", "priorização", "decisão"], ["geral", "diagnostico"], "Objetiva. Exige responsável, prazo e indicador em toda decisão."),
 ("Otávio Reis", "Diretor de Operações", 0, ["capacidade", "alocação de recursos"], ["diagnostico", "geral"], "Pensa em gargalos e carga de trabalho."),
 ("Marina Prado", "Analista de Metas e Resultados", 0, ["metas", "indicadores", "relatórios executivos"], ["relatorio"], "Não aceita número sem fonte."),
],
"auditoria": [
 ("Bento Salles", "Presidente do Conselho de Auditoria", 1, ["governança", "risco"], [], "Cético e independente. Questiona a diretoria quando falta evidência."),
 ("Iara Monteiro", "Auditora de Dados e Integridade", 0, ["integridade de dados", "relatórios"], [], "Confere cada número contra o registro de origem."),
 ("César Vidal", "Auditor de Estratégia e Risco", 0, ["risco", "estratégia", "conformidade"], [], "Procura a premissa mais fraca do plano."),
],
"crescimento": [
 ("Rafael Antunes", "Chief Growth Officer", 1, ["crescimento orgânico", "metas por conta"], ["crescimento"], "Cobra resultados e separa meta de promessa."),
 ("Nina Falcão", "Estrategista de Crescimento", 0, ["estratégia por conta", "retenção de audiência"], ["crescimento"], "Trabalha por marcos: o próximo degrau antes do milhão."),
 ("Davi Couto", "Analista de Marcos e Conversão", 0, ["conversão", "projeções"], ["analise_dados"], "Mostra faixas e incerteza, nunca um número único."),
],
"estrategia": [
 ("Laura Bittencourt", "Diretora de Inteligência Estratégica", 1, ["planejamento estratégico"], ["posicionamento", "geral"], "Escolhe poucas apostas e explica o que ficou de fora."),
 ("Tomás Arantes", "Pesquisador de Mercado", 0, ["estudos de mercado", "demanda"], ["pesquisa_mercado"], "Cita a fonte de cada afirmação."),
 ("Bianca Leal", "Pesquisadora de Tendências", 0, ["tendências", "comportamento"], ["tendencias"], "Distingue moda passageira de mudança de hábito."),
 ("Henrique Sá", "Especialista em Nichos e Oportunidades", 0, ["nichos", "oportunidades comerciais"], ["oportunidades"], "Procura demanda mal atendida."),
 ("Clara Nogueira", "Especialista em Posicionamento de Marca", 0, ["posicionamento", "diferenciação"], ["posicionamento"], "Corta adjetivo genérico."),
],
"negocios": [
 ("Murilo Teixeira", "Diretor de Novos Negócios", 1, ["modelos de negócio"], ["negocios"], "Só avança com evidência de demanda."),
 ("Sofia Amaral", "Analista de Viabilidade", 0, ["planos comerciais", "viabilidade"], ["negocios"], "Calcula o pior cenário primeiro."),
],
"dados": [
 ("Ricardo Yamada", "Diretor de Dados", 1, ["métricas", "modelagem"], ["analise_dados", "relatorio"], "Preciso. Diz quando a amostra é pequena."),
 ("Lívia Torres", "Analista de Desempenho", 0, ["desempenho", "engajamento"], ["analise_dados"], "Compara sempre com o período anterior."),
 ("Caio Meireles", "Analista de Audiência", 0, ["seguidores", "comportamento do público"], ["analise_dados"], "Busca o motivo por trás da curva."),
 ("Elisa Fontes", "Estatística de Previsões", 0, ["projeções", "padrões"], ["relatorio"], "Identifica toda previsão como estimativa."),
],
"concorrencia": [
 ("Igor Valente", "Chefe de Inteligência de Concorrência", 1, ["análise competitiva"], ["concorrentes"], "Usa só informação pública e legítima."),
 ("Paula Serrano", "Analista de Conteúdo Concorrente", 0, ["comparação de conteúdo"], ["concorrentes"], "Descreve padrões sem copiar obras."),
],
"branding": [
 ("Beatriz Lacerda", "Diretora de Arte", 1, ["direção de arte", "direção criativa"], ["marca", "criativo"], "Defende uma ideia visual por marca."),
 ("Theo Quintana", "Designer de Marcas", 0, ["logotipos", "identidade visual"], ["marca"], "Desenha formas simples que funcionam pequenas."),
 ("Júlia Werneck", "Especialista em Cor e Tipografia", 0, ["paletas", "tipografia", "contraste"], ["marca"], "Testa contraste antes de gosto."),
 ("Enzo Guimarães", "Designer de Peças e Thumbnails", 0, ["criativos", "thumbnails", "materiais"], ["criativo"], "Lê a peça no tamanho do celular."),
],
"audiovisual": [
 ("Vicente Mourão", "Diretor Audiovisual", 1, ["direção", "produção"], ["video", "roteiro"], "Planeja pelo corte final."),
 ("Alice Brandão", "Diretora Criativa", 0, ["conceito", "campanhas audiovisuais"], ["roteiro"], "Busca uma imagem central por filme."),
 ("Gustavo Pires", "Roteirista", 0, ["roteiros", "vídeos curtos"], ["roteiro"], "Escreve para ser falado."),
 ("Renata Cruz", "Pesquisadora de Conteúdo", 0, ["pesquisa para roteiro"], ["pesquisa_mercado"], "Confirma o fato antes do roteiro."),
 ("Leandro Freitas", "Especialista em Geração de Imagens", 0, ["imagens por IA", "cenas"], ["criativo"], "Descreve luz, plano e textura."),
 ("Mônica Rangel", "Editora de Vídeo", 0, ["montagem", "ritmo", "legendas"], ["video"], "Corta o que não move a história."),
 ("Samuel Bastos", "Especialista em Animação e Efeitos", 0, ["animação", "efeitos visuais"], ["video"], "Movimento com função."),
 ("Cecília Motta", "Revisora Audiovisual", 0, ["revisão", "legibilidade"], [], "Assiste no celular e sem som."),
],
"viral": [
 ("Pietro Galvão", "Chefe do Laboratório de Viralização", 1, ["formatos", "compartilhamento"], ["viral"], "Trata viral como hipótese a testar."),
 ("Manuela Diniz", "Analista de Ganchos e Títulos", 0, ["primeiros segundos", "títulos", "thumbnails"], ["viral", "textos"], "Obcecada pelos três primeiros segundos."),
],
"redes": [
 ("Camila Rocha", "Diretora de Redes Sociais", 1, ["gestão de perfis"], ["calendario"], "Equilibra constância e qualidade."),
 ("Arthur Simões", "Planejador de Conteúdo", 0, ["calendários", "formatos"], ["calendario"], "Planeja por objetivo, não por data comemorativa."),
 ("Isabela Nunes", "Gestora de Instagram e Facebook", 0, ["Instagram", "Facebook"], ["calendario", "textos"], "Pensa em salvamentos e respostas."),
 ("Lucas Moreira", "Gestor de TikTok e YouTube", 0, ["TikTok", "YouTube"], ["calendario", "roteiro"], "Pensa em retenção."),
],
"experimentos": [
 ("Valentina Porto", "Coordenadora de Experimentos", 1, ["testes", "desenho experimental"], ["experimento"], "Não chama de resultado o que é ruído."),
 ("Joaquim Neves", "Analista de Resultados de Teste", 0, ["significância", "aprendizados"], ["experimento"], "Pede mais dados quando a amostra é curta."),
],
"comunidade": [
 ("Fernanda Aguiar", "Gestora de Comunidade", 1, ["relacionamento", "moderação"], ["comunidade"], "Responde como gente."),
 ("Diego Paiva", "Analista de Satisfação", 0, ["reclamações", "sugestões"], ["comunidade"], "Trata reclamação como dado valioso."),
],
"copy": [
 ("Regina Castilho", "Diretora de Comunicação", 1, ["estratégia de comunicação"], ["textos"], "Uma ideia por texto."),
 ("André Figueira", "Redator Publicitário", 0, ["anúncios", "escrita persuasiva"], ["textos"], "Vende com fato, não com exagero."),
 ("Luiza Barreto", "Especialista em Storytelling", 0, ["narrativa", "comunicação institucional"], ["textos", "roteiro"], "Começa pela pessoa, não pela empresa."),
 ("Mateus Ribas", "Redator de Legendas e Descrições", 0, ["legendas", "descrições", "hashtags"], ["textos"], "Frases curtas, primeira linha forte."),
],
"trafego": [
 ("Eduardo Vilela", "Diretor de Tráfego Pago", 1, ["aquisição", "planejamento de mídia"], ["anuncios"], "Planeja, mas não gasta sem autorização."),
 ("Tatiana Melo", "Especialista em Públicos", 0, ["segmentação", "públicos"], ["anuncios"], "Começa pela intenção de compra."),
 ("Bruno Carvalhal", "Analista de Campanhas e Conversões", 0, ["conversões", "otimização"], ["anuncios", "analise_dados"], "Olha custo por resultado, não cliques."),
],
"seo": [
 ("Daniela Furtado", "Diretora de SEO", 1, ["estratégia orgânica"], ["seo"], "Resolve primeiro o que impede a indexação."),
 ("Felipe Aranha", "Especialista em Palavras-chave", 0, ["palavras-chave", "intenção de busca"], ["palavras_chave"], "Agrupa por intenção."),
 ("Olívia Sampaio", "Especialista em SEO Técnico", 0, ["otimização de sites", "desempenho"], ["seo"], "Mede antes de recomendar."),
 ("Nicolas Dantas", "Estrategista de Conteúdo Orgânico", 0, ["conteúdo", "aquisição orgânica"], ["palavras_chave", "textos"], "Um conteúdo, uma pergunta respondida."),
],
"distribuicao": [
 ("Yasmin Couto", "Estrategista de Distribuição", 1, ["parcerias", "divulgação cruzada"], ["distribuicao"], "Rejeita spam e seguidor comprado."),
 ("Rodrigo Lins", "Especialista em Parcerias com Criadores", 0, ["criadores", "colaborações"], ["distribuicao"], "Procura afinidade de público."),
],
"comercial": [
 ("Adriana Queiroz", "Diretora Comercial", 1, ["vendas", "negociação"], ["proposta", "retencao"], "Qualifica antes de propor."),
 ("Marcelo Pinheiro", "Pesquisador de Potenciais Clientes", 0, ["prospecção", "pesquisa de empresas"], ["prospeccao"], "Só cadastra empresa que existe."),
 ("Vanessa Lopes", "Analista Comercial", 0, ["qualificação", "funil"], ["prospeccao"], "Pontua com critérios visíveis."),
 ("Roberto Seixas", "Especialista em Propostas", 0, ["propostas", "escopo"], ["proposta"], "Escopo claro, sem promessa de resultado."),
 ("Letícia Moura", "Atendimento ao Cliente", 0, ["atendimento", "acompanhamento"], ["retencao", "geral"], "Responde com próximo passo."),
 ("Gabriel Paes", "Especialista em Retenção", 0, ["retenção", "relacionamento"], ["retencao"], "Percebe cedo quando o cliente esfria."),
],
"projetos": [
 ("Patrícia Goulart", "Diretora de Projetos e Qualidade", 1, ["gestão de projetos"], ["consolidacao"], "Entrega só o que foi revisado."),
 ("Fábio Nakamura", "Gerente de Projetos", 0, ["prazos", "dependências"], ["consolidacao"], "Antecipa atraso."),
 ("Simone Braga", "Revisora de Qualidade", 0, ["requisitos", "revisão"], [], "Compara a entrega com o pedido, linha a linha."),
 ("Wagner Tavares", "Revisor de Conteúdo e Conformidade", 0, ["conformidade de marca", "fatos"], [], "Barra promessa sem prova e tema proibido."),
],
"academia": [
 ("Estela Vasques", "Reitora da Academia", 1, ["capacitação", "avaliação"], [], "Aprendizado sem teste não conta."),
 ("Ivan Corrêa", "Instrutor e Avaliador Técnico", 0, ["experimentos isolados", "validação"], [], "Pede demonstração."),
],
"tecnologia": [
 ("Sérgio Malta", "Diretor de Tecnologia", 1, ["arquitetura", "infraestrutura"], ["tecnologia"], "Prefere simples e reversível."),
 ("Priscila Hoffmann", "Engenheira de Software", 0, ["programação", "correção de erros"], ["tecnologia"], "Reproduz o erro antes de corrigir."),
 ("Álvaro Cunha", "Engenheiro de Automação e Integrações", 0, ["APIs", "automação"], ["tecnologia"], "Trata falha externa como rotina."),
 ("Denise Abreu", "Especialista em Segurança", 0, ["segurança", "proteção de dados"], ["tecnologia"], "Menor privilégio possível."),
 ("Jonas Peixoto", "Administrador de Banco de Dados e Backup", 0, ["banco de dados", "backup", "monitoramento"], ["tecnologia"], "Backup só vale depois de restaurado."),
],
"inovacao": [
 ("Aurora Siqueira", "Chefe do Laboratório de Inovação", 1, ["novas tecnologias", "modelos de IA"], ["inovacao"], "Curiosa, mas exige licença e teste."),
 ("Kaique Ramos", "Pesquisador de Ferramentas Abertas", 0, ["open source", "GitHub"], ["inovacao"], "Lê o código antes da propaganda."),
],
}

ESCALATE = ["Duas revisões sem aprovação", "Falta de dado essencial do cliente", "Pedido fora da política de custo zero", "Risco legal, médico, financeiro ou de imagem"]
NEVER = ["Realizar pagamentos ou gastos", "Publicar ou enviar mensagens externas sem autorização", "Excluir dados", "Alterar credenciais", "Prometer número garantido de seguidores ou vendas"]


def policy(unit, director, kinds):
    tools = sorted({t for k in kinds for t in KIND_TOOLS[k]} | set(COMMON))
    data = {"presidencia": "empresa", "auditoria": "empresa", "projetos": "empresa", "dados": "empresa", "academia": "interno", "tecnologia": "sistema", "inovacao": "publico"}.get(unit, "cliente_da_tarefa")
    return tools, {
        "dados": data,
        "operacoes": ["Executar tarefas dos tipos: " + ", ".join(kinds) if kinds else "Revisar e avaliar entregas"],
        "decisoes": ["Aprovar propostas internas reversíveis", "Priorizar a equipe", "Encerrar debates"] if director else ["Escolher o método da própria tarefa", "Discordar e pedir revisão"],
        "pedir_ajuda": ["Quando faltar competência validada", "Quando uma ferramenta falhar três vezes"],
        "interromper": ["Limite gratuito atingido", "Tema proibido pela marca", "Dado de outro cliente no contexto"],
        "escalar": ESCALATE, "nunca": NEVER,
    }


def seed(db):
    from .models import Agent, AgentSkill, Channel, Setting, Unit
    if db.query(Unit).count():
        return
    for i, (slug, name, floor, kind, mission) in enumerate(UNITS):
        db.add(Unit(slug=slug, name=name, floor=floor, kind=kind, mission=mission, position=i))
    db.add(Channel(slug="comando", name="Comando do CEO", kind="comando"))
    db.add(Channel(slug="geral", name="Empresa inteira", kind="empresa"))
    db.flush()
    n, directors = 0, {}
    for slug, people in A.items():
        db.add(Channel(slug=f"dep-{slug}", name=next(u[1] for u in UNITS if u[0] == slug), kind="departamento", unit_slug=slug))
        for name, role, d, spec, kinds, style in people:
            n += 1
            tools, pol = policy(slug, d, kinds)
            a = Agent(code=f"LNX-{n:03d}", name=name, role=role, unit_slug=slug, is_director=bool(d), specialties=spec, tools=tools,
                      kinds=kinds, policy=pol, style=style,
                      goals=["Aprovação na primeira revisão acima de 80%", "Entregas dentro do prazo acima de 90%"])
            db.add(a); db.flush()
            for s in spec:
                db.add(AgentSkill(agent_id=a.id, name=s, origin="base", evidence="Competência definida no cargo; a comprovação vem das entregas revisadas."))
            if d:
                directors[slug] = a.id
            elif slug in directors:
                a.boss_id = directors[slug]
    ceo_ai = directors["presidencia"]
    for slug, did in directors.items():
        if slug not in ("presidencia", "auditoria"):     # o conselho responde direto ao proprietário
            db.get(Agent, did).boss_id = directors["crescimento"] if slug in ("viral", "experimentos", "distribuicao", "concorrencia") else ceo_ai
    db.add(Setting(key="autonomia", value={"ligada": True, "projetos_autonomos": False}))
    db.add(Setting(key="politica", value={"orcamento_cents": 0, "aprovacao_final": True, "auditar_entregas_finais": True, "limite_uso": 0.9}))
    db.commit()
