"""Conectar Instagram pelo login oficial do próprio Instagram (Business Login for Instagram).

O proprietário clica em "Conectar Instagram", entra na conta na página do Instagram e autoriza.
A LENIX nunca vê a senha: recebe só um código, troca por um token de 60 dias, guarda cifrado
e renova sozinha antes de vencer.
"""
import os, re, secrets
from datetime import timedelta
from urllib.parse import urlencode
import httpx
from . import config, kinds
from .db import now
from .models import Account, Client, Goal, Setting
from .security import decrypt, encrypt, log

AUTH = os.getenv("LENIX_IG_AUTH_URL", "https://www.instagram.com/oauth/authorize")
# Login unificado (apps criados na Meta depois de out/2026): janela do Facebook com um ID de configuração
DIALOG = os.getenv("LENIX_FB_DIALOG_URL", "https://www.facebook.com/v25.0/dialog/oauth")
TOKEN = os.getenv("LENIX_IG_TOKEN_URL", "https://api.instagram.com/oauth/access_token")
SCOPES = "instagram_business_basic,instagram_business_content_publish,instagram_business_manage_comments"
VALIDADE_ESTADO = timedelta(minutes=15)


class IgError(Exception): pass


def host():
    """graph.instagram.com sem a versão: é onde ficam a troca e a renovação do token."""
    from .social import GRAPH
    return re.sub(r"/v\d+(\.\d+)?$", "", GRAPH["ig"])


def creds(db):
    i = kinds.setting(db, "integracoes")
    return (str(i.get("ig_app_id") or os.getenv("LENIX_IG_APP_ID", "")).strip(), decrypt(i.get("ig_secret_enc", "")) or os.getenv("LENIX_IG_APP_SECRET", "").strip())


def config_id(db):
    """Com o ID de configuração, a LENIX usa o login unificado da Meta; sem ele, o login do Instagram."""
    return str(kinds.setting(db, "integracoes").get("ig_config_id") or os.getenv("LENIX_IG_CONFIG_ID", "")).strip()


def redirect_uri(base=""):
    return f"{(config.PUBLIC_URL or base).rstrip('/')}/api/instagram/retorno"


def status(db, base=""):
    app_id, sec = creds(db); uri = redirect_uri(base)
    motivo = ("Conectar o Instagram exige a LENIX hospedada (versão do Render ou outro endereço https). Na página do Claude não existe endereço de retorno." if config.ARTIFACT
              else "" if uri.startswith("https://") else "O Instagram só devolve o login para endereços https. Hospede a LENIX (veja docs/HOSPEDAGEM.md) ou defina LENIX_PUBLIC_URL.")
    return {"configurado": bool(app_id and sec), "app_id": app_id, "config_id": config_id(db), "modo": "meta" if config_id(db) else "instagram", "endereco_retorno": uri, "pronto": bool(app_id and sec) and not motivo, "motivo": motivo}


def save_creds(db, app_id, secret, cfg=None):
    i = dict(kinds.setting(db, "integracoes"))
    if cfg is not None:
        if cfg and not re.fullmatch(r"\d{5,25}", cfg.strip()): raise IgError("O ID da configuração tem só números.")
        i["ig_config_id"] = cfg.strip()
    if app_id is not None:
        if app_id and not re.fullmatch(r"\d{5,25}", app_id.strip()): raise IgError("O ID do app do Instagram tem só números.")
        i["ig_app_id"] = app_id.strip()
    if secret: i["ig_secret_enc"] = encrypt(secret.strip())
    db.merge(Setting(key="integracoes", value=i))


def start(db, client_id, account_id=None, base=""):
    st = status(db, base)
    if st["motivo"]: raise IgError(st["motivo"])
    if not st["configurado"]: raise IgError("Falta cadastrar o app do Instagram (uma vez só) em Redes sociais > Conectar Instagram.")
    if not db.get(Client, client_id): raise IgError("Cliente não encontrado.")
    t0 = now(); s = {k: v for k, v in kinds.setting(db, "ig_estados").items() if v.get("ate", "") > t0.isoformat()}
    tok = secrets.token_urlsafe(24); s[tok] = {"cliente": client_id, "conta": account_id, "ate": (t0 + VALIDADE_ESTADO).isoformat()}
    db.merge(Setting(key="ig_estados", value=s))
    if st["config_id"]:      # login unificado: as permissões vêm da configuração criada no painel da Meta
        return DIALOG + "?" + urlencode({"client_id": st["app_id"], "config_id": st["config_id"], "redirect_uri": st["endereco_retorno"], "response_type": "code", "override_default_response_type": "true", "state": tok})
    # force_reauth deixa escolher outra conta quando a agência atende vários clientes
    return AUTH + "?" + urlencode({"client_id": st["app_id"], "redirect_uri": st["endereco_retorno"], "response_type": "code", "scope": SCOPES, "state": tok, "force_reauth": "true"})


def _req(method, url, **k):
    try: r = httpx.request(method, url, timeout=30, **k)
    except httpx.HTTPError as e: raise IgError(f"O Instagram não respondeu ({type(e).__name__}).")
    try: j = r.json()
    except ValueError: j = {}
    if r.status_code >= 400 or (isinstance(j, dict) and j.get("error")):
        e = j.get("error") if isinstance(j, dict) else None
        msg = (e.get("message") if isinstance(e, dict) else None) or j.get("error_message") or (e if isinstance(e, str) else "") or f"resposta {r.status_code}"
        raise IgError(f"O Instagram recusou: {msg}")
    return j


def finish(db, code, state, base="", actor="Proprietário"):
    s = dict(kinds.setting(db, "ig_estados")); e = s.pop(state or "", None); db.merge(Setting(key="ig_estados", value=s))
    if not e or e.get("ate", "") < now().isoformat(): raise IgError("O pedido de conexão expirou ou não veio desta LENIX. Clique em Conectar Instagram de novo.")
    if not code: raise IgError("O Instagram não enviou a autorização.")
    app_id, sec = creds(db)
    code = code.split("#")[0]
    if config_id(db): return _finish_meta(db, code, e, app_id, sec, base, actor)                                                            # o Instagram acrescenta "#_" ao código
    a1 = _req("POST", TOKEN, data={"client_id": app_id, "client_secret": sec, "grant_type": "authorization_code", "redirect_uri": redirect_uri(base), "code": code})
    a1 = (a1.get("data") or [a1])[0] if isinstance(a1.get("data"), list) else a1
    if "instagram_business_content_publish" not in str(a1.get("permissions", "instagram_business_content_publish")):
        raise IgError("A permissão de publicar não foi concedida. Conecte de novo e deixe todas as opções marcadas.")
    a2 = _req("GET", f"{host()}/access_token", params={"grant_type": "ig_exchange_token", "client_secret": sec, "access_token": a1["access_token"]})
    tk = a2["access_token"]; exp = now() + timedelta(seconds=int(a2.get("expires_in") or 5184000))
    from .social import GRAPH
    me = _req("GET", f"{GRAPH['ig']}/me", params={"fields": "user_id,username,account_type"}, headers={"Authorization": f"Bearer {tk}"})
    uid, user = str(me.get("user_id") or me.get("id") or a1.get("user_id", "")), (me.get("username") or "").lstrip("@")
    if not user: raise IgError("O Instagram não informou o nome da conta.")
    a = db.get(Account, e["conta"]) if e.get("conta") else None
    a = a or db.query(Account).filter_by(client_id=e["cliente"], platform="instagram", external_id=uid).first() or db.query(Account).filter_by(client_id=e["cliente"], platform="instagram", handle=user).first()
    if not a:
        a = Account(client_id=e["cliente"], platform="instagram", handle=user); db.add(a); db.flush()
        db.add(Goal(account_id=a.id)); db.flush()
    a.handle, a.external_id, a.token_enc, a.token_expires_at = user, uid, encrypt(tk), exp
    a.status, a.status_note = "conectada", f"Conectada pelo login do Instagram. Renovação automática antes de {exp:%d/%m/%Y}."
    log(db, actor, "conectou_instagram", "conta", a.id, f"@{user}")
    from . import social
    social.sync(db, a)
    if a.status != "conectada": a.status_note = f"Login feito, mas a leitura falhou: {a.status_note}"
    return a


def _finish_meta(db, code, e, app_id, sec, base, actor):
    """Login unificado: troca o código por um token de usuário do sistema (não vence) e liga as contas escolhidas."""
    from .social import GRAPH
    from . import social
    t = _req("GET", f"{GRAPH['fb']}/oauth/access_token", params={"client_id": app_id, "client_secret": sec, "redirect_uri": redirect_uri(base), "code": code})
    tk = t["access_token"]; exp = now() + timedelta(seconds=int(t["expires_in"])) if t.get("expires_in") else None
    contas = _req("GET", f"{GRAPH['fb']}/me/assigned_instagram_accounts", params={"fields": "id,username", "access_token": tk}).get("data", [])
    if not contas: raise IgError("Nenhum Instagram foi liberado no login. Conecte de novo e marque a conta do Instagram; se continuar, inclua business_management nas permissões da configuração.")
    alvo = db.get(Account, e["conta"]) if e.get("conta") else None; feitas = []
    for c in contas:
        uid, user = str(c["id"]), (c.get("username") or "").lstrip("@")
        a = (alvo if alvo and (not feitas) and (alvo.handle in (user, "") or len(contas) == 1) else None) or db.query(Account).filter_by(client_id=e["cliente"], platform="instagram", external_id=uid).first() or db.query(Account).filter_by(client_id=e["cliente"], platform="instagram", handle=user).first()
        if not a:
            a = Account(client_id=e["cliente"], platform="instagram", handle=user); db.add(a); db.flush(); db.add(Goal(account_id=a.id)); db.flush()
        a.handle, a.external_id, a.token_enc, a.token_expires_at, a.login = user or a.handle, uid, encrypt(tk), exp, "meta"
        a.status, a.status_note = "conectada", "Conectada pelo login da Meta." + (f" A autorização vence em {exp:%d/%m/%Y}." if exp else " A autorização não vence; para cortar o acesso, remova o app no Meta Business.")
        log(db, actor, "conectou_instagram", "conta", a.id, f"@{a.handle}")
        social.sync(db, a)
        if a.status != "conectada": a.status_note = f"Login feito, mas a leitura falhou: {a.status_note}"
        feitas.append(a)
    return feitas[0]


def refresh_all(db):
    """Renova tokens com menos de 15 dias de validade (o Instagram só renova tokens com mais de 24 h)."""
    n = 0; t0 = now()
    for a in db.query(Account).filter(Account.platform == "instagram", Account.token_enc != "", Account.token_expires_at != None, Account.token_expires_at < t0 + timedelta(days=15)).all():  # noqa: E711
        if (a.login or "") == "meta":            # token do login unificado não se renova: avisa para reconectar
            if a.token_expires_at < t0 + timedelta(days=7):
                from .engine import notify
                notify(db, f"Reconecte o Instagram @{a.handle}", "A autorização da Meta está perto de vencer.", "/redes")
            continue
        if a.token_expires_at < t0:
            a.status, a.status_note = "erro", "A autorização do Instagram venceu. Clique em Reconectar."; continue
        try:
            j = _req("GET", f"{host()}/refresh_access_token", params={"grant_type": "ig_refresh_token", "access_token": decrypt(a.token_enc)})
            a.token_enc, a.token_expires_at = encrypt(j["access_token"]), t0 + timedelta(seconds=int(j.get("expires_in") or 5184000)); n += 1
        except IgError as e:
            a.status_note = f"Não renovou a autorização: {e}"
            from .engine import notify
            notify(db, f"Reconecte o Instagram @{a.handle}", str(e), "/redes")
    return n
