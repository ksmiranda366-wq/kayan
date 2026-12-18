"""Redes sociais pelas APIs oficiais. O que a API não permite fica como fluxo manual assistido."""
import secrets
from datetime import timedelta
import httpx, os
from . import config, kinds, ops, tools
from .db import now
from .models import *
from .security import decrypt, log

GRAPH = {"ig": os.getenv("LENIX_IG_URL", "https://graph.instagram.com/v25.0"), "fb": os.getenv("LENIX_FB_URL", "https://graph.facebook.com/v25.0"), "tt": os.getenv("LENIX_TIKTOK_URL", "https://open.tiktokapis.com/v2")}

# Capacidade por plataforma: "sim", "nao" ou "condicao", com a explicação que a interface mostra
CAPS = {
 "instagram": {"metricas": ("sim", "Conta profissional com token"), "publicar": ("sim", "Imagem, vídeo, Reels e Stories em conta profissional. Para contas de terceiros, a Meta exige revisão do aplicativo"), "comentarios": ("sim", "Ler e responder com a permissão de comentários"), "mensagens": ("condicao", "Exige permissão de mensagens e revisão da Meta; feito no app do Instagram"), "perfil": ("nao", "A API não altera biografia, foto nem nome")},
 "facebook": {"metricas": ("sim", "Página com token de página"), "publicar": ("sim", "Texto, foto e vídeo em Páginas"), "comentarios": ("sim", "Ler e responder em publicações da Página"), "mensagens": ("condicao", "Exige revisão da Meta"), "perfil": ("condicao", "Feito na própria Página")},
 "youtube": {"metricas": ("sim", "Dados públicos do canal com chave gratuita"), "publicar": ("condicao", "Exige OAuth e verificação do Google; envio manual assistido"), "comentarios": ("sim", "Leitura de comentários públicos; resposta manual"), "mensagens": ("nao", "O YouTube não tem mensagens diretas"), "perfil": ("condicao", "Feito no YouTube Studio")},
 "tiktok": {"metricas": ("sim", "Conta com token autorizado"), "publicar": ("condicao", "Sem auditoria do TikTok, só publica de forma privada; envio manual assistido"), "comentarios": ("nao", "Sem acesso na API aberta"), "mensagens": ("nao", "Sem acesso na API aberta"), "perfil": ("nao", "A API não altera o perfil")},
 "outra": {k: ("nao", "Registro manual") for k in ("metricas", "publicar", "comentarios", "mensagens", "perfil")},
}


class SocialError(Exception): pass


def igh(a: Account):
    """Login unificado da Meta fala com graph.facebook.com; o login do Instagram, com graph.instagram.com."""
    return GRAPH["fb"] if (a.login or "") == "meta" else GRAPH["ig"]


def call(method, url, **k):
    try: r = httpx.request(method, url, timeout=60, **k)
    except httpx.HTTPError as e: raise SocialError(f"A plataforma não respondeu ({type(e).__name__}).")
    try: j = r.json()
    except ValueError: j = {}
    e = j.get("error") if isinstance(j, dict) else None
    if r.status_code >= 400 or (isinstance(e, dict) and e.get("code") not in (None, "ok", 0)):
        raise SocialError((e or {}).get("message") if isinstance(e, dict) and e.get("message") else f"A plataforma respondeu {r.status_code}.")
    return j


def fetch(db, a: Account):
    """Métricas reais do dia, direto da plataforma."""
    tk = decrypt(a.token_enc); H = {"Authorization": f"Bearer {tk}"}
    if a.platform == "youtube":
        try:
            c = tools.yt_channel(kinds.yt_key(db), a.handle, a.external_id); v = tools.yt_videos(kinds.yt_key(db), uploads=c["uploads"], n=20)
        except tools.ToolError as e: raise SocialError(str(e))
        a.external_id = c["id"]
        if c["oculto"]: raise SocialError("O canal oculta o número de inscritos.")
        return {"followers": c["seguidores"], "posts": c["videos"], "views": sum(x["views"] for x in v), "likes": sum(x["likes"] for x in v), "comments": sum(x["comentarios"] for x in v)}
    if not tk: raise SocialError("Falta o token de acesso desta conta.")
    if a.platform == "instagram":
        G = igh(a)
        if (a.login or "") == "meta": m = call("GET", f"{G}/{a.external_id}", params={"fields": "id,username,followers_count,media_count"}, headers=H)
        else: m = call("GET", f"{G}/me", params={"fields": "user_id,username,followers_count,media_count"}, headers=H); a.external_id = str(m.get("user_id") or m.get("id") or a.external_id)
        md = call("GET", f"{igh(a)}/{a.external_id}/media", params={"fields": "id,like_count,comments_count,timestamp", "limit": 25}, headers=H).get("data", []); out = {"followers": m["followers_count"], "posts": m.get("media_count", 0), "likes": sum(x.get("like_count", 0) for x in md), "comments": sum(x.get("comments_count", 0) for x in md)}
        try:
            for x in call("GET", f"{igh(a)}/{a.external_id}/insights", params={"metric": "reach,views", "period": "day", "metric_type": "total_value"}, headers=H).get("data", []): out[x["name"]] = x.get("total_value", {}).get("value", 0)
        except SocialError: pass        # conta sem permissão de insights: mantém o que a API liberou
        return out
    if a.platform == "facebook":
        m = call("GET", f"{GRAPH['fb']}/{a.external_id or 'me'}", params={"fields": "id,name,followers_count"}, headers=H); a.external_id = m["id"]; return {"followers": m.get("followers_count", 0)}
    if a.platform == "tiktok":
        u = call("GET", f"{GRAPH['tt']}/user/info/", params={"fields": "open_id,display_name,follower_count,likes_count,video_count"}, headers=H)["data"]["user"]; a.external_id = u.get("open_id", ""); return {"followers": u.get("follower_count", 0), "posts": u.get("video_count", 0), "likes": u.get("likes_count", 0)}
    raise SocialError("Esta plataforma usa registro manual.")


def put_metric(db, a, day, source, **v):
    m = db.query(Metric).filter_by(account_id=a.id, day=day).first()
    if not m: m = Metric(account_id=a.id, day=day); db.add(m)
    for k, x in v.items(): setattr(m, k, max(0, int(x or 0)))
    m.source = source; db.flush(); return m


def sync(db, a: Account):
    try:
        d = fetch(db, a); put_metric(db, a, ops.local_today(), "api", **{k: v for k, v in d.items() if k in ("followers", "posts", "views", "reach", "likes", "comments", "shares")}); a.status, a.status_note, a.last_sync = "conectada", "", now()
        for m in ops.check_milestones(db, a):
            from .engine import notify
            notify(db, f"{a.handle} passou de {ops.num(m)} seguidores", link="/crescimento")
        return True
    except SocialError as e:
        a.status = "erro" if (a.token_enc or a.platform == "youtube") else "aguardando"; a.status_note = str(e)[:500]; return False


def public_media(db, f: File):
    """As APIs da Meta baixam a mídia de um endereço público. O link é aleatório e só existe para mídia aprovada."""
    if not config.PUBLIC_URL.startswith("https"): raise SocialError("Para publicar mídia, a LENIX precisa estar hospedada com endereço https (LENIX_PUBLIC_URL).")
    if not f.public_token: f.public_token = secrets.token_urlsafe(24); db.commit()
    return f"{config.PUBLIC_URL}/midia/{f.public_token}/{'video.mp4' if f.mime.startswith('video') else 'imagem.jpg'}"


def publish(db, p: Post, actor):
    """Publica só conteúdo aprovado. Grava o identificador devolvido pela plataforma como prova."""
    if p.status not in ("aprovado", "programado", "erro"): raise SocialError("Só é possível publicar conteúdo aprovado.")
    if p.external_id: raise SocialError("Esta publicação já foi enviada.")
    a = db.get(Account, p.account_id) if p.account_id else None
    if not a: raise SocialError("Escolha a conta de destino.")
    if a.client_id != p.client_id: raise SocialError("A conta pertence a outro cliente.")
    tk = decrypt(a.token_enc); H = {"Authorization": f"Bearer {tk}"}
    if CAPS[a.platform]["publicar"][0] != "sim": raise SocialError(f"Publicação automática indisponível: {CAPS[a.platform]['publicar'][1]}. Use \"Marcar como publicado\".")
    if not tk: raise SocialError("Conecte a conta com um token de acesso.")
    f = db.get(File, p.file_id) if p.file_id else None; cap = (p.caption + ("\n\n" + " ".join(p.hashtags) if p.hashtags else "")).strip()
    try:
        if a.platform == "instagram":
            if not f: raise SocialError("O Instagram exige imagem ou vídeo.")
            b = {"caption": cap}; u = public_media(db, f)
            if f.mime.startswith("video"): b.update(media_type="STORIES" if p.format == "story" else "REELS", video_url=u)
            else: b.update(image_url=u, **({"media_type": "STORIES"} if p.format == "story" else {}))
            c = call("POST", f"{igh(a)}/{a.external_id}/media", json=b, headers=H)["id"]; import time
            for i in range(30):
                s = call("GET", f"{igh(a)}/{c}", params={"fields": "status_code"}, headers=H).get("status_code", "FINISHED")
                if s == "FINISHED": break
                if s in ("ERROR", "EXPIRED"): raise SocialError("O Instagram não conseguiu processar a mídia.")
                time.sleep(4)
            else: raise SocialError("O Instagram ainda está processando a mídia. Tente de novo em alguns minutos.")
            p.external_id = call("POST", f"{igh(a)}/{a.external_id}/media_publish", json={"creation_id": c}, headers=H)["id"]
            try: p.url = call("GET", f"{igh(a)}/{p.external_id}", params={"fields": "permalink"}, headers=H).get("permalink", "")
            except SocialError: pass
        else:
            if f and f.mime.startswith("video"): r = call("POST", f"{GRAPH['fb']}/{a.external_id}/videos", json={"file_url": public_media(db, f), "description": cap}, headers=H)
            elif f: r = call("POST", f"{GRAPH['fb']}/{a.external_id}/photos", json={"url": public_media(db, f), "caption": cap}, headers=H)
            else: r = call("POST", f"{GRAPH['fb']}/{a.external_id}/feed", json={"message": cap}, headers=H)
            p.external_id = str(r.get("post_id") or r["id"])
    except SocialError as e:
        p.status, p.error = "erro", str(e); log(db, actor, "publicacao_falhou", "post", p.id, str(e)); db.commit(); raise
    p.status, p.published_at, p.published_via, p.error = "publicado", now(), "api", ""; log(db, actor, "publicou", "post", p.id, p.external_id); db.commit(); return p


def pull_comments(db, a: Account):
    tk = decrypt(a.token_enc); H = {"Authorization": f"Bearer {tk}"}; got = []
    if a.platform == "instagram" and tk:
        for m in call("GET", f"{igh(a)}/{a.external_id}/media", params={"fields": "id", "limit": 10}, headers=H).get("data", []): got += [(c["id"], c.get("username", ""), c.get("text", "")) for c in call("GET", f"{igh(a)}/{m['id']}/comments", params={"fields": "id,username,text"}, headers=H).get("data", [])]
    elif a.platform == "facebook" and tk:
        for m in call("GET", f"{GRAPH['fb']}/{a.external_id}/feed", params={"fields": "id,comments{id,from,message}", "limit": 10}, headers=H).get("data", []): got += [(c["id"], (c.get("from") or {}).get("name", ""), c.get("message", "")) for c in (m.get("comments") or {}).get("data", [])]
    elif a.platform == "youtube":
        try: got = [(c["id"], c["snippet"]["topLevelComment"]["snippet"]["authorDisplayName"], c["snippet"]["topLevelComment"]["snippet"]["textOriginal"]) for c in tools.yt("commentThreads", kinds.yt_key(db), part="snippet", allThreadsRelatedToChannelId=a.external_id, maxResults=50).get("items", [])]
        except tools.ToolError as e: raise SocialError(str(e))
    else: raise SocialError(CAPS[a.platform]["comentarios"][1])
    n = 0
    for i, who, txt in got:
        if txt and not db.query(Interaction).filter_by(account_id=a.id, external_id=i).first(): db.add(Interaction(account_id=a.id, external_id=i, author=who, text=txt[:2000], category=tools.classify(txt))); n += 1
    db.flush(); return n


def send_reply(db, i: Interaction, actor):
    if i.status != "aprovada": raise SocialError("A resposta precisa de aprovação antes do envio.")
    a = db.get(Account, i.account_id); H = {"Authorization": f"Bearer {decrypt(a.token_enc)}"}
    if not i.external_id or a.platform not in ("instagram", "facebook") or not a.token_enc: raise SocialError("Envio automático indisponível para esta conta. Copie a resposta e publique pela plataforma.")
    call("POST", f"{igh(a)}/{i.external_id}/replies" if a.platform == "instagram" else f"{GRAPH['fb']}/{i.external_id}/comments", json={"message": i.reply}, headers=H); i.status = "respondida"; log(db, actor, "respondeu_comentario", "interacao", i.id)
