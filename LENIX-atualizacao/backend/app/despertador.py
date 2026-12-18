"""Mantém o serviço gratuito do Render acordado: chama o próprio endereço público a cada 4 minutos.
No Render gratuito, o servidor dorme depois de 15 minutos sem visitas e às vezes não volta sozinho."""
import os, threading, time
import httpx
from . import config


def _loop(url):
    while True:
        time.sleep(240)
        try: httpx.get(url + "/api/health", timeout=30)
        except Exception: pass


def start():
    url = (config.PUBLIC_URL or os.getenv("RENDER_EXTERNAL_URL", "")).rstrip("/")
    if url.startswith("https://") and not config.ARTIFACT and os.getenv("LENIX_AUTO_PING", "1") == "1":
        threading.Thread(target=_loop, args=(url,), daemon=True, name="despertador").start(); return True
    return False
