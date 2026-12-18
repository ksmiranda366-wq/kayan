"""Configuração central. Tudo vem de variáveis de ambiente; nada sensível fica no código."""
import logging, os, re, secrets
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
DATA = Path(os.getenv("LENIX_DATA_DIR", BASE / "data"))
DATA.mkdir(parents=True, exist_ok=True)


def _db_url() -> str:
    url = os.getenv("DATABASE_URL", "")
    if not url.strip():      # tolera nome digitado errado no painel da hospedagem (ex.: "xDATABASE_URL")
        url = next((v for k, v in sorted(os.environ.items()) if "DATABASE_URL" in k.upper() and v.strip()), "")
    url = re.sub(r"\s+", "", url)                       # endereço colado de tela estreita vem com quebras de linha
    m = re.search(r"postgres(?:ql)?://[^'\"]+", url)     # aceita também o comando "psql 'postgresql://...'" copiado inteiro
    url = m.group(0) if m else url.strip("'\"")
    if not url:
        if os.getenv("RENDER"):
            logging.getLogger("lenix").error("DATABASE_URL não encontrada: os dados ficam num arquivo temporário e somem quando o servidor reinicia.")
        return f"sqlite:///{DATA / 'lenix.db'}"
    for p in ("postgres://", "postgresql://"):
        if url.startswith(p):
            return "postgresql+psycopg://" + url[len(p):]
    return url


def _secret() -> str:
    s = os.getenv("LENIX_SECRET", "").strip()
    if s:
        return s
    f = DATA / ".secret"           # só para uso local; na nuvem defina LENIX_SECRET
    if not f.exists():
        f.write_text(secrets.token_urlsafe(48))
        f.chmod(0o600)
    return f.read_text().strip()


DATABASE_URL = _db_url()
SECRET = _secret()
SETUP_CODE = os.getenv("LENIX_SETUP_CODE", "").strip()
CRON_TOKEN = os.getenv("LENIX_CRON_TOKEN", "").strip()
WORKER = os.getenv("LENIX_WORKER", "1") == "1"
WORKER_IDLE = int(os.getenv("LENIX_WORKER_IDLE_SECONDS", "600"))
STATIC = Path(os.getenv("LENIX_STATIC_DIR", BASE.parent / "frontend" / "dist"))
COOKIE_SECURE = os.getenv("LENIX_COOKIE_SECURE", "auto")
TZ = os.getenv("LENIX_TZ", "America/Sao_Paulo")
MAX_UPLOAD = int(os.getenv("LENIX_MAX_UPLOAD_MB", "15")) * 1024 * 1024
STORAGE_QUOTA = int(os.getenv("LENIX_STORAGE_QUOTA_MB", "600")) * 1024 * 1024
ALLOW_PRIVATE_FETCH = os.getenv("LENIX_ALLOW_PRIVATE_FETCH", "0") == "1"   # apenas testes
PUBLIC_URL = os.getenv("LENIX_PUBLIC_URL", os.getenv("RENDER_EXTERNAL_URL", "")).rstrip("/")
ARTIFACT = os.getenv("LENIX_ARTIFACT", "0") == "1"      # rodando dentro de uma página do Claude (Pyodide)
VERSION = "1.1.0"
