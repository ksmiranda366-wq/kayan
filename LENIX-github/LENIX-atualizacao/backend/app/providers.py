"""Camada independente de provedores de IA: limites, contingência, consumo e trava de custo zero."""
import base64, json, re, time
from datetime import timedelta
import httpx
from sqlalchemy import func
from . import config
from .db import Session, now
from .models import Provider, Setting, Usage
from .security import decrypt

# Limites conservadores: o painel permite ajustar ao que o provedor mostrar na sua conta.
PRESETS = {
 "gemini": dict(name="Google Gemini", base_url="https://generativelanguage.googleapis.com/v1beta", model="gemini-3.5-flash-lite", image_model="", rpm=5, rpd=100,
    key_url="https://aistudio.google.com/apikey", free_note="Use um projeto SEM conta de faturamento vinculada. No plano gratuito, o Google pode usar o conteúdo enviado para melhorar seus produtos: não envie dados sensíveis de clientes."),
 "groq": dict(name="Groq", base_url="https://api.groq.com/openai/v1", model="openai/gpt-oss-120b", image_model="", rpm=10, rpd=100,
    key_url="https://console.groq.com/keys", free_note="Conta gratuita, sem cartão. Os limites são por organização."),
 "cloudflare": dict(name="Cloudflare Workers AI", base_url="https://api.cloudflare.com/client/v4/accounts/SEU_ACCOUNT_ID/ai", model="@cf/openai/gpt-oss-20b", image_model="@cf/black-forest-labs/flux-1-schnell", rpm=10, rpd=60,
    key_url="https://dash.cloudflare.com/profile/api-tokens", free_note="10.000 neurons por dia no plano Workers Free. Mantenha o plano Free: no Paid, o excedente é cobrado. Gera texto e imagem."),
 "openrouter": dict(name="OpenRouter (modelos :free)", base_url="https://openrouter.ai/api/v1", model="openai/gpt-oss-20b:free", image_model="", rpm=10, rpd=45,
    key_url="https://openrouter.ai/keys", free_note="Só modelos com final :free são aceitos pela trava de custo."),
 "claude": dict(name="Claude (nesta página)", base_url="claude://pagina", model="claude", image_model="", rpm=60, rpd=400,
    key_url="", free_note="Disponível só quando a LENIX roda como página do Claude. Usa o seu plano do Claude, sem chave e sem custo extra."),
 "ollama": dict(name="Ollama (modelo local)", base_url="http://localhost:11434/v1", model="qwen3:4b", image_model="", rpm=60, rpd=5000,
    key_url="https://ollama.com/download", free_note="Roda no seu computador ou servidor próprio. Custo zero, mas exige memória."),
 "outro": dict(name="Outro compatível com OpenAI", base_url="", model="", image_model="", rpm=5, rpd=50, key_url="", free_note="Confirme nos termos do serviço que o uso é gratuito e sem cobrança por excedente."),
}


class NoProvider(Exception):
    """Nenhum provedor disponível agora. `code`: sem_ia (nada configurado) ou limite (cota esgotada)."""
    def __init__(self, code, msg, retry=None):
        super().__init__(msg); self.code, self.retry = code, retry


class NeedAI(NoProvider):
    """A resposta vem da página do Claude, fora do Python: a tarefa espera e é retomada quando chegar."""
    def __init__(self): super().__init__("navegador", "Aguardando a resposta do Claude nesta página.")


class ProviderError(Exception):
    def __init__(self, msg, kind="erro", retry=60):
        super().__init__(msg); self.kind, self.retry = kind, retry


def cost_block(p: Provider) -> str:
    """Motivo pelo qual a política de R$ 0,00 impede o uso, ou vazio."""
    if p.preset == "openrouter" and not p.model.endswith(":free"):
        return "A política de custo zero só aceita modelos do OpenRouter terminados em :free."
    if p.preset == "gemini" and re.search(r"pro|image|video|veo|imagen|omni|argon", p.model):
        return "Esse modelo do Gemini não faz parte do plano gratuito. Use um modelo Flash, Flash-Lite ou Gemma."
    if p.preset == "claude" and not config.ARTIFACT:
        return "O Claude como provedor só existe quando a LENIX roda como página do Claude."
    if p.preset not in ("ollama", "claude") and not p.free_confirmed:
        return "Confirme que a conta está no plano gratuito, sem cartão nem cobrança por excedente."
    return ""


def usage_today(db, pid, kind=None):
    q = db.query(func.count(Usage.id)).filter(Usage.provider_id == pid, Usage.at >= now() - timedelta(hours=24))
    return (q.filter(Usage.kind == kind) if kind else q).scalar() or 0


def _limit_ratio(db):
    s = db.get(Setting, "politica")
    return float((s.value if s else {}).get("limite_uso", 0.9))


def availability(db, p: Provider):
    """(disponível?, motivo, quando tentar de novo)"""
    if not p.enabled:
        return False, "Desativado", None
    why = cost_block(p)
    if why:
        return False, why, None
    if p.preset not in ("ollama", "claude") and not p.key_enc:
        return False, "Falta a chave de acesso", None
    if p.cooldown_until and p.cooldown_until > now():
        return False, "Em pausa após falha ou limite do provedor", p.cooldown_until
    if usage_today(db, p.id) >= int(p.rpd * _limit_ratio(db)):
        first = db.query(func.min(Usage.at)).filter(Usage.provider_id == p.id, Usage.at >= now() - timedelta(hours=24)).scalar()
        return False, "Margem de segurança do limite diário atingida", (first or now()) + timedelta(hours=24)
    minute = db.query(Usage.at).filter(Usage.provider_id == p.id, Usage.at >= now() - timedelta(seconds=60)).order_by(Usage.at).all()
    if len(minute) >= p.rpm:
        return False, "Limite por minuto", minute[0][0] + timedelta(seconds=61)
    return True, "", None


def has_ai(db) -> bool:
    return any(p.enabled and not cost_block(p) and (p.key_enc or p.preset in ("ollama", "claude")) for p in db.query(Provider))


def _err(r: httpx.Response):
    txt = r.text[:400]
    try:
        j = r.json(); j = j[0] if isinstance(j, list) else j
        e = j.get("error") or (j.get("errors") or [{}])[0]
        txt = (e.get("message") if isinstance(e, dict) else str(e)) or txt
    except Exception:
        pass
    if r.status_code == 429:
        try:
            wait = float(r.headers.get("retry-after", "60"))
        except ValueError:
            wait = 60
        return ProviderError(f"Limite do provedor: {txt[:300]}", "limite", min(max(wait, 5), 86400))
    if r.status_code in (401, 403):
        return ProviderError(f"Acesso negado pelo provedor: {txt[:300]}", "credencial", 3600)
    return ProviderError(f"HTTP {r.status_code}: {txt[:300]}", "erro", 60 if r.status_code >= 500 else 600)


def _claude(system, messages, want_json):
    import hashlib
    from .models import AiCache
    k = hashlib.sha256(json.dumps([system, messages, want_json], ensure_ascii=False).encode()).hexdigest()
    with Session() as db:
        c = db.get(AiCache, k)
        if c and c.status == "pronta": return c.answer
        if c and c.status == "erro": e = c.error; db.delete(c); db.commit(); raise ProviderError(e or "O Claude não respondeu.", "erro", 120)
        if not c: db.add(AiCache(key=k, system=system, messages=messages, want_json=want_json)); db.commit()
    raise NeedAI()


def _call_text(p, key, system, messages, max_tokens, want_json):
    if p.preset == "claude":
        t = _claude(system, messages, want_json); return t, len(system + json.dumps(messages)) // 4, len(t) // 4
    if p.preset == "gemini":
        body = {"system_instruction": {"parts": [{"text": system}]},
                "contents": [{"role": "model" if m["role"] == "assistant" else "user", "parts": [{"text": m["content"]}]} for m in messages],
                "generationConfig": {"maxOutputTokens": max_tokens, "temperature": 0.7, **({"responseMimeType": "application/json"} if want_json else {})}}
        r = httpx.post(f"{p.base_url.rstrip('/')}/models/{p.model}:generateContent", json=body, headers={"x-goog-api-key": key}, timeout=120)
        if r.status_code != 200:
            raise _err(r)
        j = r.json()
        parts = ((j.get("candidates") or [{}])[0].get("content") or {}).get("parts") or []
        text = "".join(x.get("text", "") for x in parts if not x.get("thought"))
        u = j.get("usageMetadata", {})
        tin, tout = u.get("promptTokenCount", 0), u.get("candidatesTokenCount", 0) + u.get("thoughtsTokenCount", 0)
    else:
        base = p.base_url.rstrip("/") + ("/v1" if p.preset == "cloudflare" else "")
        body = {"model": p.model, "messages": [{"role": "system", "content": system}, *messages], "max_tokens": max_tokens, "temperature": 0.7}
        if want_json and p.preset in ("groq", "ollama"):
            body["response_format"] = {"type": "json_object"}
        r = httpx.post(f"{base}/chat/completions", json=body, headers={"Authorization": f"Bearer {key}"} if key else {}, timeout=180)
        if r.status_code != 200:
            raise _err(r)
        j = r.json()
        text = ((j.get("choices") or [{}])[0].get("message") or {}).get("content") or ""
        u = j.get("usage") or {}
        tin, tout = u.get("prompt_tokens", 0), u.get("completion_tokens", 0)
    text = re.sub(r"<think>.*?</think>", "", text, flags=re.S).strip()
    if not text:
        raise ProviderError("O modelo devolveu resposta vazia.", "erro", 30)
    return text, int(tin or 0), int(tout or 0)


def _run(fn, kind, agent_id, task_id, need=lambda p: True):
    """Percorre os provedores por prioridade; em falha, registra, pausa e passa ao próximo."""
    errors, retry = [], []
    with Session() as db:
        ps = [p for p in db.query(Provider).order_by(Provider.priority, Provider.id) if p.enabled and need(p)]
        usable = False
        for p in ps:
            ok, why, when = availability(db, p)
            if not ok:
                if when:
                    retry.append(when); usable = True
                errors.append(f"{p.name}: {why}")
                continue
            usable = True
            key, t0 = decrypt(p.key_enc), time.time()
            u = Usage(provider_id=p.id, kind=kind, agent_id=agent_id, task_id=task_id, ok=False)
            db.add(u); db.commit()          # reserva a cota antes da chamada e libera a transação
            try:
                try:
                    res, tin, tout = fn(p, key)
                except NeedAI:
                    db.delete(u); db.commit(); raise
                u.ok, u.tokens_in, u.tokens_out, u.ms = True, tin, tout, int((time.time() - t0) * 1000)
                p.status, p.last_error, p.cooldown_until = "ok", "", None
                db.commit()
                return res, f"ia:{p.preset}/{(p.image_model if kind == 'imagem' else p.model)}"
            except (ProviderError, httpx.HTTPError) as e:
                k = getattr(e, "kind", "erro"); wait = getattr(e, "retry", 60)
                u.ms = int((time.time() - t0) * 1000)
                p.status, p.last_error = ("limite" if k == "limite" else "erro"), (str(e) or type(e).__name__)[:500]
                p.cooldown_until = now() + timedelta(seconds=wait)
                retry.append(p.cooldown_until); errors.append(f"{p.name}: {p.last_error}")
                db.commit()
    if not usable:
        raise NoProvider("sem_ia", "Nenhum provedor de IA ativo. Cadastre um em Configurações > Inteligência artificial." + (" " + "; ".join(errors) if errors else ""))
    raise NoProvider("limite", "Provedores indisponíveis no momento. " + "; ".join(errors), min(retry) if retry else None)


def chat(system, messages, max_tokens=2500, want_json=False, agent_id=None, task_id=None):
    if isinstance(messages, str):
        messages = [{"role": "user", "content": messages}]
    return _run(lambda p, k: _call_text(p, k, system, messages, max_tokens, want_json), "texto", agent_id, task_id)


def parse_json(text):
    t = re.sub(r"^```(?:json)?|```$", "", text.strip(), flags=re.M).strip()
    for cand in (t, t[t.find("{"): t.rfind("}") + 1] if "{" in t else "", t[t.find("["): t.rfind("]") + 1] if "[" in t else ""):
        try:
            return json.loads(cand)
        except Exception:
            continue
    return None


def chat_json(system, messages, **k):
    """Pede JSON e tenta uma correção se a resposta vier malformada."""
    if isinstance(messages, str):
        messages = [{"role": "user", "content": messages}]
    sysj = system + "\nResponda somente com JSON válido, sem comentários nem cercas de código."
    t, eng = chat(sysj, messages, want_json=True, **k)
    d = parse_json(t)
    if d is None:
        t, eng = chat(sysj, [*messages, {"role": "assistant", "content": t[:3000]}, {"role": "user", "content": "Isso não é JSON válido. Reenvie somente o JSON corrigido."}], want_json=True, **k)
        d = parse_json(t)
    return d, eng


def image(prompt, agent_id=None, task_id=None) -> tuple[bytes, str]:
    def call(p, key):
        r = httpx.post(f"{p.base_url.rstrip('/')}/run/{p.image_model}", json={"prompt": prompt[:2000], "steps": 4}, headers={"Authorization": f"Bearer {key}"}, timeout=120)
        if r.status_code != 200:
            raise _err(r)
        if r.headers.get("content-type", "").startswith("image/"):
            return r.content, 0, 0
        b = (r.json().get("result") or {}).get("image")
        if not b:
            raise ProviderError("O provedor não devolveu imagem.")
        return base64.b64decode(b), 0, 0
    return _run(call, "imagem", agent_id, task_id, need=lambda p: p.preset == "cloudflare" and bool(p.image_model))


def has_image(db):
    return any(p.enabled and p.preset == "cloudflare" and p.image_model and p.key_enc and not cost_block(p) for p in db.query(Provider))


def list_models(p: Provider):
    """Consulta o catálogo real do provedor: nomes de modelo mudam com frequência."""
    key = decrypt(p.key_enc)
    if p.preset == "gemini":
        r = httpx.get(f"{p.base_url.rstrip('/')}/models?pageSize=200", headers={"x-goog-api-key": key}, timeout=20)
        if r.status_code != 200:
            raise _err(r)
        return [m["name"].removeprefix("models/") for m in r.json().get("models", []) if "generateContent" in m.get("supportedGenerationMethods", [])]
    if p.preset == "cloudflare":
        r = httpx.get(f"{p.base_url.rstrip('/')}/models/search?per_page=200", headers={"Authorization": f"Bearer {key}"}, timeout=20)
        if r.status_code != 200:
            raise _err(r)
        return [m["name"] for m in r.json().get("result", [])]
    r = httpx.get(f"{p.base_url.rstrip('/')}/models", headers={"Authorization": f"Bearer {key}"} if key else {}, timeout=20)
    if r.status_code != 200:
        raise _err(r)
    ids = [m["id"] for m in r.json().get("data", [])]
    return [i for i in ids if i.endswith(":free")] if p.preset == "openrouter" else ids
