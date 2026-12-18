import os, tempfile
from tests import fake
URL = fake.start()
os.environ.update(LENIX_DATA_DIR=tempfile.mkdtemp(), LENIX_WORKER="0", LENIX_SECRET="teste", LENIX_ALLOW_PRIVATE_FETCH="1", LENIX_CRON_TOKEN="tok", LENIX_PUBLIC_URL="https://lenix.example", LENIX_NEWS_URL=URL + "/news", LENIX_WIKI_URL=URL + "/wiki", LENIX_NOMINATIM_URL=URL + "/nominatim",
                  LENIX_OVERPASS_URL=URL + "/overpass", LENIX_GITHUB_URL=URL + "/gh", LENIX_YOUTUBE_URL=URL + "/yt", LENIX_IG_URL=URL + "/ig", LENIX_IG_TOKEN_URL=URL + "/igapi/oauth/access_token", LENIX_FB_URL=URL + "/fb")
if os.getenv("TEST_DATABASE_URL"): os.environ["DATABASE_URL"] = os.environ["TEST_DATABASE_URL"]
else: os.environ.pop("DATABASE_URL", None)
import pytest
from fastapi.testclient import TestClient


class C(TestClient):
    def request(self, method, url, **k):
        k["headers"] = {"x-lenix": "1", **(k.get("headers") or {})}
        return super().request(method, url, **k)


def ok(r, code=200):
    assert r.status_code == code, r.text
    return r.json()


@pytest.fixture
def url(): return URL


@pytest.fixture
def app():
    """Empresa recém-instalada a cada teste."""
    from app import main, security
    from app.db import Base, engine
    Base.metadata.drop_all(engine); Base.metadata.create_all(engine)
    security.limiter.h.clear(); fake.CALLS.clear(); fake.MODE.clear(); fake.MODE.update(llm="ok", reject=0)
    main.init(); return main.app


@pytest.fixture
def ceo(app):
    c = C(app); ok(c.post("/api/setup", json={"nome": "Kayan", "email": "ceo@lenix.com", "senha": "senha-forte-1"})); return c


@pytest.fixture
def ai(ceo):
    """Proprietário com um provedor de IA simulado ativo."""
    ok(ceo.post("/api/providers", json={"preset": "outro", "name": "Simulado", "base_url": URL + "/v1", "model": "m", "chave": "k", "free_confirmed": True, "rpm": 1000, "rpd": 10000})); return ceo


@pytest.fixture
def cli(ceo):
    c = ok(ceo.post("/api/r/clients", json={"name": "Café Aurora", "segment": "cafeteria", "website": URL + "/site"})); return c["id"]


@pytest.fixture
def new(app): return lambda: C(app)
