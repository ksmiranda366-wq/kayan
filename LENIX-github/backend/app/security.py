import base64, hashlib, hmac, ipaddress, os, secrets, socket, threading, time
from datetime import timedelta
from urllib.parse import urljoin, urlparse
import httpx
from cryptography.fernet import Fernet, InvalidToken
from fastapi import Depends, HTTPException, Request
from . import config
from .db import get_db, now
from .models import OpLog, User, UserSession

COOKIE = "lenix_session"
_f = Fernet(base64.urlsafe_b64encode(hashlib.sha256(("enc:" + config.SECRET).encode()).digest()))


def encrypt(v: str) -> str:
    return _f.encrypt(v.encode()).decode() if v else ""


def decrypt(v: str) -> str:
    if not v:
        return ""
    try:
        return _f.decrypt(v.encode()).decode()
    except InvalidToken:
        return ""       # LENIX_SECRET mudou: a credencial precisa ser cadastrada de novo


def _scrypt(p: bytes, salt: bytes) -> bytes:
    if hasattr(hashlib, "scrypt"): return hashlib.scrypt(p, salt=salt, n=2**14, r=8, p=1)
    from cryptography.hazmat.primitives.kdf.scrypt import Scrypt
    return Scrypt(salt=salt, length=64, n=2**14, r=8, p=1).derive(p)


def hash_password(p: str) -> str:
    salt = os.urandom(16)
    h = _scrypt(p.encode(), salt)
    return f"scrypt${salt.hex()}${h.hex()}"


def check_password(p: str, stored: str) -> bool:
    try:
        _, salt, h = stored.split("$")
        return hmac.compare_digest(_scrypt(p.encode(), bytes.fromhex(salt)).hex(), h)
    except ValueError:
        return False


DUMMY = hash_password("x" * 12)     # iguala o tempo de resposta quando o e-mail não existe


def th(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def open_session(db, user: User, request: Request) -> str:
    t = secrets.token_urlsafe(32)
    db.query(UserSession).filter(UserSession.expires_at < now()).delete()
    db.add(UserSession(token_hash=th(t), user_id=user.id, expires_at=now() + timedelta(days=14),
                       ip=client_ip(request), agent=request.headers.get("user-agent", "")[:300]))
    user.last_login = now()
    db.commit()
    return t


def client_ip(r: Request) -> str:
    # atrás de proxy (Render etc.) o uvicorn já aplica X-Forwarded-For via --proxy-headers
    return r.client.host if r.client else ""


def is_https(r: Request) -> bool:
    if config.COOKIE_SECURE != "auto":
        return config.COOKIE_SECURE == "1"
    return r.url.scheme == "https" or r.headers.get("x-forwarded-proto") == "https"


def current_user(request: Request, db=Depends(get_db)) -> User:
    t = request.cookies.get(COOKIE)
    s = db.get(UserSession, th(t)) if t else None
    if not s or s.expires_at < now():
        raise HTTPException(401, "Entre na sua conta para continuar.")
    u = db.get(User, s.user_id)
    if not u or not u.active:
        raise HTTPException(401, "Conta desativada.")
    request.state.user = u
    return u


def owner(u: User = Depends(current_user)) -> User:
    if u.role != "owner":
        raise HTTPException(403, "Área exclusiva do proprietário.")
    return u


def portal_user(u: User = Depends(current_user)) -> User:
    if u.role != "client" or not u.client_id:
        raise HTTPException(403, "Área exclusiva de clientes.")
    return u


class RateLimit:
    """Janela deslizante em memória: suficiente para uma instância única (plano gratuito)."""
    def __init__(self):
        self.h, self.l = {}, threading.Lock()

    def hit(self, key: str, limit: int, window: int):
        t = time.time()
        with self.l:
            q = [x for x in self.h.get(key, []) if x > t - window]
            if len(q) >= limit:
                raise HTTPException(429, "Muitas tentativas. Aguarde alguns minutos e tente de novo.")
            q.append(t)
            self.h[key] = q
            if len(self.h) > 5000:
                self.h = {k: v for k, v in self.h.items() if v and v[-1] > t - 3600}


limiter = RateLimit()


def log(db, actor, action, entity="", entity_id="", detail=""):
    db.add(OpLog(actor=str(actor)[:120], action=action, entity=entity, entity_id=str(entity_id), detail=str(detail)[:2000]))


# ---------- acesso à web protegido contra SSRF ----------
class FetchBlocked(Exception):
    pass


def _check_host(url: str):
    u = urlparse(url)
    if u.scheme not in ("http", "https") or not u.hostname:
        raise FetchBlocked("Endereço inválido: use http:// ou https://.")
    if config.ALLOW_PRIVATE_FETCH:
        return
    if u.port not in (None, 80, 443):
        raise FetchBlocked("Porta não permitida.")
    try:
        infos = socket.getaddrinfo(u.hostname, u.port or 443)
    except OSError:
        raise FetchBlocked(f"O endereço {u.hostname} não foi encontrado.")
    for i in infos:
        ip = ipaddress.ip_address(i[4][0].split("%")[0])
        if not ip.is_global or ip.is_multicast:
            raise FetchBlocked("Endereços internos não são permitidos.")


def safe_get(url: str, max_bytes=2_000_000, timeout=15, headers=None):
    """GET com limite de tamanho; revalida o destino em cada redirecionamento."""
    h = {"User-Agent": "LenixBot/1.0 (auditoria solicitada pelo proprietario)", "Accept-Language": "pt-BR,pt;q=0.9", **(headers or {})}
    with httpx.Client(timeout=timeout, follow_redirects=False) as c:
        t0 = time.time()
        for _ in range(6):
            _check_host(url)
            with c.stream("GET", url, headers=h) as r:
                if r.is_redirect:
                    url = urljoin(url, r.headers.get("location", ""))
                    continue
                buf = b""
                for chunk in r.iter_bytes():
                    buf += chunk
                    if len(buf) > max_bytes:
                        break
                return {"url": url, "status": r.status_code, "headers": dict(r.headers), "body": buf[:max_bytes],
                        "text": buf[:max_bytes].decode(r.encoding or "utf-8", "replace"), "ms": int((time.time() - t0) * 1000)}
    raise FetchBlocked("Redirecionamentos demais.")
