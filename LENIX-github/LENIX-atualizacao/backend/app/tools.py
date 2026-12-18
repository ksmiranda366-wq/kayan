"""Ferramentas dos agentes. Todas consultam fontes públicas e gratuitas e devolvem a origem do dado."""
import json, os, re
from collections import Counter
from html.parser import HTMLParser
from urllib.parse import quote, quote_plus, urljoin, urlparse
from xml.etree import ElementTree
import httpx
from .memory import norm, words
from .security import FetchBlocked, safe_get

API = {  # endereços oficiais; substituíveis por variável de ambiente
 "news": os.getenv("LENIX_NEWS_URL", "https://news.google.com/rss/search"),
 "wiki": os.getenv("LENIX_WIKI_URL", "https://pt.wikipedia.org/w/api.php"),
 "nominatim": os.getenv("LENIX_NOMINATIM_URL", "https://nominatim.openstreetmap.org/search"),
 "overpass": os.getenv("LENIX_OVERPASS_URL", "https://overpass-api.de/api/interpreter"),
 "github": os.getenv("LENIX_GITHUB_URL", "https://api.github.com"),
 "youtube": os.getenv("LENIX_YOUTUBE_URL", "https://www.googleapis.com/youtube/v3"),
}
UA = {"User-Agent": "LenixAI/1.0 (plataforma de marketing; uso moderado)"}


class ToolError(Exception):
    pass


def _get(url, params=None, headers=None, timeout=30):
    try:
        r = httpx.get(url, params=params, headers={**UA, **(headers or {})}, timeout=timeout, follow_redirects=True)
    except httpx.HTTPError as e:
        raise ToolError(str(e) if "modo página" in str(e) else f"{urlparse(url).hostname} não respondeu ({type(e).__name__}).")
    if r.status_code != 200:
        raise ToolError(f"{urlparse(url).hostname} respondeu {r.status_code}.")
    return r


# ---------- leitura e auditoria de sites ----------
class Page(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.title, self.lang, self.meta, self.links, self.imgs = "", "", {}, [], []
        self.heads, self.text, self.canonical, self.schema = [], [], "", 0
        self._skip, self._h, self._t, self._blank = 0, None, False, None

    def handle_starttag(self, tag, a):
        a = {k: v or "" for k, v in a}
        if tag == "html": self.lang = a.get("lang", "")
        elif tag == "title": self._t = True
        elif tag == "meta":
            k = (a.get("name") or a.get("property") or "").lower()
            if k: self.meta[k] = a.get("content", "")
        elif tag == "a" and a.get("href"): self.links.append(a["href"])
        elif tag == "img": self.imgs.append(a)
        elif tag == "link" and "canonical" in a.get("rel", ""): self.canonical = a.get("href", "")
        elif tag in ("h1", "h2", "h3"): self._h = [tag, ""]
        if tag == "script" and "ld+json" in a.get("type", ""): self.schema += 1
        if tag in ("script", "style", "noscript", "svg", "template"): self._skip += 1

    def handle_endtag(self, tag):
        if tag in ("script", "style", "noscript", "svg", "template"): self._skip = max(0, self._skip - 1)
        elif tag == "title": self._t = False
        elif tag in ("h1", "h2", "h3") and self._h:
            self.heads.append((self._h[0], " ".join(self._h[1].split()))); self._h = None

    def handle_data(self, d):
        if self._t: self.title += d
        if self._skip: return
        if self._h: self._h[1] += d
        if d.strip() and not self._t: self.text.append(d.strip())


def read_site(url):
    if not re.match(r"https?://", url):
        url = "https://" + url
    try:
        r = safe_get(url)
    except FetchBlocked as e:
        raise ToolError(str(e))
    except httpx.HTTPError as e:
        raise ToolError(f"O site {urlparse(url).hostname} não respondeu ({type(e).__name__}).")
    p = Page(); p.feed(r["text"])
    host = urlparse(r["url"]).hostname
    inner = {urljoin(r["url"], l).split("#")[0] for l in p.links if urlparse(urljoin(r["url"], l)).hostname == host}
    return {"url": r["url"], "status": r["status"], "ms": r["ms"], "bytes": len(r["body"]), "headers": r["headers"], "titulo": " ".join(p.title.split()),
            "descricao": p.meta.get("description", ""), "idioma": p.lang, "meta": p.meta, "titulos": p.heads, "texto": " ".join(p.text)[:30000],
            "links_internos": len(inner), "links_externos": len({l for l in p.links if l.startswith("http") and urlparse(l).hostname != host}),
            "imagens": len(p.imgs), "sem_alt": sum("alt" not in i for i in p.imgs), "canonical": p.canonical, "schema": p.schema}


def seo_audit(url):
    """Verificações técnicas feitas no HTML real. Cada item guarda a evidência medida."""
    s = read_site(url); origin = "{0.scheme}://{0.netloc}".format(urlparse(s["url"])); C = []

    def add(nome, ok, medido, acao, peso):
        C.append({"nome": nome, "ok": bool(ok), "medido": str(medido), "acao": "" if ok else acao, "peso": peso})

    def exists(path):
        try:
            r = safe_get(origin + path, 300_000, 10); return r["status"] == 200, r
        except Exception:
            return False, None
    t, d, h1 = s["titulo"], s["descricao"], [x for k, x in s["titulos"] if k == "h1"]
    add("Página responde sem erro", s["status"] == 200, f"HTTP {s['status']}", "Corrigir o erro do servidor antes de qualquer outra ação.", 5)
    add("Conexão segura", s["url"].startswith("https"), urlparse(s["url"]).scheme, "Ativar HTTPS.", 4)
    add("Permite indexação", "noindex" not in (s["meta"].get("robots", "") + s["headers"].get("x-robots-tag", "")).lower(), s["meta"].get("robots", "sem restrição"), "Remover noindex se a página deve aparecer no Google.", 5)
    add("Título entre 15 e 65 caracteres", 15 <= len(t) <= 65, f"{len(t)} caracteres: {t[:80]}", "Escrever um título único com o termo principal no início.", 4)
    add("Descrição entre 70 e 165 caracteres", 70 <= len(d) <= 165, f"{len(d)} caracteres", "Escrever uma descrição que responda ao que a pessoa procura.", 3)
    add("Um único título H1", len(h1) == 1, f"{len(h1)} encontrado(s)", "Manter um H1 que descreva a página.", 3)
    add("Subtítulos H2", any(k == "h2" for k, _ in s["titulos"]), sum(k == "h2" for k, _ in s["titulos"]), "Organizar o conteúdo com H2.", 2)
    n = len(s["texto"].split()); add("Conteúdo com ao menos 300 palavras", n >= 300, f"{n} palavras no HTML", "Ampliar o conteúdo ou verificar se ele só aparece via JavaScript.", 3)
    add("Imagens com texto alternativo", s["sem_alt"] == 0, f"{s['sem_alt']} de {s['imagens']} sem alt", "Descrever as imagens no atributo alt.", 2)
    add("Preparado para celular", "viewport" in s["meta"], "viewport presente" if "viewport" in s["meta"] else "viewport ausente", "Adicionar a meta viewport e revisar o layout no celular.", 4)
    add("Idioma declarado", s["idioma"], s["idioma"] or "ausente", "Declarar lang=\"pt-BR\".", 1)
    add("Endereço canônico", s["canonical"], s["canonical"][:80] or "ausente", "Adicionar link rel=canonical.", 2)
    add("Dados estruturados", s["schema"], f"{s['schema']} bloco(s) JSON-LD", "Adicionar Schema.org do tipo de negócio.", 2)
    add("Prévia de compartilhamento", "og:title" in s["meta"] and "og:image" in s["meta"], "Open Graph completo" if "og:image" in s["meta"] else "Open Graph incompleto", "Definir og:title, og:description e og:image.", 2)
    add("HTML responde em até 1,5 s", s["ms"] <= 1500, f"{s['ms']} ms a partir deste servidor", "Revisar hospedagem, cache e tamanho da página.", 3)
    rb, r = exists("/robots.txt"); add("robots.txt", rb, "encontrado" if rb else "ausente", "Publicar robots.txt indicando o sitemap.", 1)
    sm, _ = exists("/sitemap.xml"); sm = sm or bool(rb and "sitemap:" in r["text"].lower()); add("Sitemap", sm, "encontrado" if sm else "ausente", "Gerar sitemap.xml e enviá-lo ao Search Console.", 2)
    tot = sum(c["peso"] for c in C)
    return {"url": s["url"], "nota": round(100 * sum(c["peso"] for c in C if c["ok"]) / tot), "itens": C, "pagina": s}


def key_terms(text, n=20):
    raw = re.findall(r"[A-Za-zÀ-ÿ]{3,}", text.lower()); ks = [(w, words(w)) for w in raw]
    seq = [(w if k else None) for w, k in ks]
    uni = Counter(w for w in seq if w); bi = Counter(f"{a} {b}" for a, b in zip(seq, seq[1:]) if a and b)
    tri = Counter(" ".join(w for w in raw[i:i + 3]) for i in range(len(raw) - 2) if seq[i] and seq[i + 2])
    out = [(k, v) for k, v in tri.most_common(n) if v > 1][:n // 3] + [(k, v) for k, v in bi.most_common(n) if v > 1][:n // 3]
    return (out + [(k, v) for k, v in uni.most_common(n) if v > 1])[:n]


# ---------- pesquisa pública ----------
def news(query, n=10):
    r = _get(API["news"], {"q": query, "hl": "pt-BR", "gl": "BR", "ceid": "BR:pt-419"})
    try:
        root = ElementTree.fromstring(r.content)
    except ElementTree.ParseError:
        raise ToolError("O serviço de notícias devolveu um formato inesperado.")
    return [{"titulo": i.findtext("title", ""), "url": i.findtext("link", ""), "data": i.findtext("pubDate", ""), "fonte": i.findtext("source", "")} for i in list(root.iter("item"))[:n]]


def wiki(query, n=3):
    j = _get(API["wiki"], {"action": "query", "format": "json", "generator": "search", "gsrsearch": query, "gsrlimit": n, "prop": "extracts|info", "inprop": "url", "exintro": 1, "explaintext": 1, "exlimit": n}).json()
    return [{"titulo": p["title"], "url": p.get("fullurl", ""), "resumo": p.get("extract", "")[:900]} for p in (j.get("query", {}).get("pages", {}) or {}).values()]


OSM = {"restaurante": '"amenity"="restaurant"', "cafeteria": '"amenity"="cafe"', "cafe": '"amenity"="cafe"', "bar": '"amenity"="bar"', "padaria": '"shop"="bakery"', "academia": '"leisure"="fitness_centre"',
       "salao": '"shop"="hairdresser"', "barbearia": '"shop"="hairdresser"', "beleza": '"shop"="beauty"', "estetica": '"shop"="beauty"', "clinica": '"amenity"="clinic"', "dentista": '"amenity"="dentist"', "odonto": '"amenity"="dentist"',
       "veterinari": '"amenity"="veterinary"', "pet": '"shop"="pet"', "hotel": '"tourism"="hotel"', "pousada": '"tourism"="guest_house"', "imobiliaria": '"office"="estate_agent"', "advoca": '"office"="lawyer"', "advogad": '"office"="lawyer"',
       "contab": '"office"="accountant"', "escola": '"amenity"="school"', "farmacia": '"amenity"="pharmacy"', "roupa": '"shop"="clothes"', "moda": '"shop"="clothes"', "mercado": '"shop"="supermarket"', "oficina": '"shop"="car_repair"',
       "floricultura": '"shop"="florist"', "otica": '"shop"="optician"', "moveis": '"shop"="furniture"', "joalheria": '"shop"="jewelry"', "livraria": '"shop"="books"'}


def segment_of(text):
    t = norm(text); return next((k for k in sorted(OSM, key=lambda k: (k != "clinica", len(k)), reverse=True) if re.search(rf"\b{k}", t)), None)


def businesses(segment, city, n=25):
    """Empresas reais cadastradas no OpenStreetMap (dados ODbL, © colaboradores)."""
    k = segment_of(segment)
    if not k:
        raise ToolError(f"Segmento \"{segment}\" sem categoria correspondente no OpenStreetMap. Use, por exemplo: {', '.join(sorted(OSM)[:12])}.")
    g = _get(API["nominatim"], {"q": city, "format": "json", "limit": 1, "featureType": "city", "countrycodes": "br"}).json()
    if not g:
        raise ToolError(f"Cidade \"{city}\" não encontrada.")
    a, b, c, d = g[0]["boundingbox"]
    q = f'[out:json][timeout:25];nwr[{OSM[k]}]["name"]({a},{c},{b},{d});out center tags 200;'
    try:
        r = httpx.post(API["overpass"], data={"data": q}, headers=UA, timeout=45)
    except httpx.HTTPError as e:
        raise ToolError(f"OpenStreetMap não respondeu ({type(e).__name__}).")
    if r.status_code != 200:
        raise ToolError(f"OpenStreetMap respondeu {r.status_code}. Tente de novo em alguns minutos.")
    out = []
    for e in r.json().get("elements", []):
        t = e.get("tags", {}); f = lambda *ks: next((t[x] for x in ks if t.get(x)), "")
        x = {"empresa": t["name"], "site": f("website", "contact:website"), "telefone": f("phone", "contact:phone", "contact:whatsapp"), "instagram": f("contact:instagram"), "email": f("email", "contact:email"),
             "endereco": ", ".join(v for v in (f("addr:street"), f("addr:housenumber"), f("addr:suburb")) if v), "url": f"https://www.openstreetmap.org/{e['type']}/{e['id']}", "segmento": k, "cidade": city}
        out.append(x)
    out.sort(key=lambda x: -(2 * bool(x["telefone"]) + bool(x["site"]) + bool(x["instagram"]) + bool(x["email"])))
    return out[:n]


def gh(path, **p):
    h = {"Accept": "application/vnd.github+json"}
    if os.getenv("GITHUB_TOKEN_LEITURA"):
        h["Authorization"] = "Bearer " + os.environ["GITHUB_TOKEN_LEITURA"]
    return _get(API["github"] + path, p, h).json()


def github_search(q, n=8):
    return [{"repo": i["full_name"], "descricao": (i.get("description") or "")[:200], "estrelas": i["stargazers_count"], "licenca": (i.get("license") or {}).get("spdx_id") or "sem licença",
             "atualizado": i.get("pushed_at", ""), "url": i["html_url"]} for i in gh("/search/repositories", q=q, sort="stars", per_page=n).get("items", [])]


RISK = [(r"\b(eval|exec)\s*\(", "Executa código montado em tempo de execução", 1), (r"curl[^\n|]*\|\s*(ba)?sh", "Baixa e executa script da internet", 3), (r"(b64decode|atob)\([^)]*\)[^\n]{0,60}(exec|eval)", "Código ofuscado em base64", 3),
        (r"(subprocess|os\.system|child_process)", "Executa comandos do sistema", 1), (r"(\.ssh/|id_rsa|\.aws/credentials|AWS_SECRET)", "Toca em credenciais locais", 3), (r"stratum\+tcp|xmrig|coinhive", "Indício de mineração", 3), (r'"(pre|post)install"\s*:', "Script automático na instalação", 2)]
FREE_LIC = {"MIT", "Apache-2.0", "BSD-2-Clause", "BSD-3-Clause", "ISC", "MPL-2.0", "Unlicense", "CC0-1.0", "0BSD"}


def github_inspect(repo):
    """Etapas 2 a 6 do protocolo: reputação, licença, código, riscos e dependências. Não baixa nem executa o projeto."""
    if not re.fullmatch(r"[\w.-]+/[\w.-]+", repo):
        raise ToolError("Informe o repositório no formato dono/projeto.")
    i = gh(f"/repos/{repo}"); lic = (i.get("license") or {}).get("spdx_id") or "sem licença"
    tree = gh(f"/repos/{repo}/git/trees/{i['default_branch']}", recursive=1).get("tree", [])
    files = [t for t in tree if t["type"] == "blob"]
    code = [f for f in files if re.search(r"\.(py|js|ts|sh|mjs|cjs)$|package\.json$|requirements.*\.txt$|pyproject\.toml$|setup\.py$", f["path"]) and f.get("size", 0) < 120_000]
    code.sort(key=lambda f: (0 if re.search(r"package\.json$|requirements|pyproject|setup\.py|install", f["path"]) else 1, f["path"].count("/"), f["path"]))
    import base64
    found, deps, read = [], [], 0
    for f in code[:18]:
        try:
            txt = base64.b64decode(gh(f"/repos/{repo}/contents/{quote(f['path'])}").get("content", "")).decode("utf-8", "replace")
        except ToolError:
            continue
        read += 1
        for rx, why, w in RISK:
            m = re.search(rx, txt, re.I)
            if m:
                found.append({"arquivo": f["path"], "linha": txt[:m.start()].count("\n") + 1, "risco": why, "peso": w})
        if f["path"].endswith("package.json"):
            try: deps += list((json.loads(txt).get("dependencies") or {}).keys())
            except ValueError: pass
        elif "requirements" in f["path"]:
            deps += [re.split(r"[<>=~!\[; ]", l)[0] for l in txt.splitlines() if l.strip() and not l.startswith(("#", "-"))]
    score = sum(x["peso"] for x in found) + (0 if lic in FREE_LIC else 2) + (2 if i.get("archived") else 0) + (1 if i["stargazers_count"] < 100 else 0)
    return {"repo": repo, "descricao": i.get("description") or "", "estrelas": i["stargazers_count"], "problemas_abertos": i.get("open_issues_count"), "arquivado": i.get("archived"), "licenca": lic, "licenca_livre": lic in FREE_LIC,
            "atualizado": i.get("pushed_at"), "arquivos": len(files), "arquivos_lidos": read, "riscos": found, "dependencias": sorted(set(deps))[:60], "risco": "alto" if score >= 5 else "medio" if score >= 2 else "baixo", "url": i["html_url"]}


# ---------- YouTube (dados públicos, chave gratuita) ----------
def yt(path, key, **p):
    if not key:
        raise ToolError("Falta a chave gratuita da YouTube Data API em Configurações > Integrações.")
    return _get(f"{API['youtube']}/{path}", {**p, "key": key}).json()


def yt_channel(key, handle="", cid=""):
    p = {"id": cid} if cid else {"forHandle": "@" + handle.lstrip("@")}
    it = yt("channels", key, part="snippet,statistics,contentDetails", **p).get("items")
    if not it:
        raise ToolError(f"Canal {handle or cid} não encontrado no YouTube.")
    c = it[0]; s = c["statistics"]
    return {"id": c["id"], "nome": c["snippet"]["title"], "seguidores": int(s.get("subscriberCount", 0)), "oculto": s.get("hiddenSubscriberCount", False), "videos": int(s.get("videoCount", 0)), "visualizacoes": int(s.get("viewCount", 0)),
            "uploads": c["contentDetails"]["relatedPlaylists"]["uploads"]}


def yt_videos(key, ids=None, uploads="", n=15, popular=False, category=""):
    if popular:
        it = yt("videos", key, part="snippet,statistics,contentDetails", chart="mostPopular", regionCode="BR", maxResults=n, **({"videoCategoryId": category} if category else {})).get("items", [])
    else:
        ids = ids or [x["contentDetails"]["videoId"] for x in yt("playlistItems", key, part="contentDetails", playlistId=uploads, maxResults=n).get("items", [])]
        it = yt("videos", key, part="snippet,statistics,contentDetails", id=",".join(ids)).get("items", []) if ids else []

    def sec(d):
        m = re.match(r"P(?:(\d+)D)?T?(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?", d); a = [int(x or 0) for x in m.groups()]
        return a[0] * 86400 + a[1] * 3600 + a[2] * 60 + a[3]
    return [{"id": v["id"], "titulo": v["snippet"]["title"], "canal": v["snippet"]["channelTitle"], "publicado": v["snippet"]["publishedAt"], "segundos": sec(v["contentDetails"]["duration"]),
             "views": int(v["statistics"].get("viewCount", 0)), "likes": int(v["statistics"].get("likeCount", 0)), "comentarios": int(v["statistics"].get("commentCount", 0)), "url": f"https://youtu.be/{v['id']}"} for v in it]


# ---------- classificação local de comentários ----------
LEX = {"reclamacao": "pessimo horrivel ruim demora atraso nao chegou defeito quebrado reclama enganos golpe cancel devolu decepc nunca mais vergonha problema errado descaso",
       "interesse": "quanto custa preco valor orcamento comprar quero encomenda entrega agendar horario disponivel link como faco para contratar tem no tamanho",
       "sugestao": "poderia podiam sugiro sugestao seria legal faltou deveria que tal tragam facam", "elogio": "amei lindo perfeito maravilh excelente otimo parabens top incrivel melhor adorei sensacional recomendo",
       "duvida": "como onde quando qual funciona serve pode tem duvida"}


def classify(text):
    t = norm(text); sc = {}
    for k, v in LEX.items():
        phrases = {"reclamacao": ["nao chegou", "nunca mais"], "interesse": ["quanto custa", "como faco para"], "sugestao": ["seria legal", "que tal"]}.get(k, [])
        toks = [w for w in v.split() if len(w) > 2 and w not in ("nao", "para", "mais", "que", "tal")]
        sc[k] = sum(1 for w in toks if re.search(rf"\b{w}", t)) + 2 * sum(p in t for p in phrases)
    if "?" in text: sc["duvida"] += 1
    best = max(("reclamacao", "interesse", "sugestao", "duvida", "elogio"), key=lambda k: sc[k])
    return best if sc[best] else "outro"
