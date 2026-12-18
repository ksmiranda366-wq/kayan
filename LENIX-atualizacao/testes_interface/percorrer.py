"""Abre todas as telas em computador e celular e falha se houver erro de JavaScript, texto quebrado ou rolagem lateral.
Uso: pip install playwright && playwright install chromium
     python testes_interface/percorrer.py http://localhost:8000 email senha"""
import asyncio, sys
from playwright.async_api import async_playwright
TELAS = ["/", "/comando", "/painel", "/projetos", "/projetos?aba=tarefas", "/aprovacoes", "/avisos", "/clientes", "/comercial", "/redes", "/redes?aba=publicacoes", "/redes?aba=comunidade", "/redes?aba=anuncios", "/crescimento", "/laboratorios", "/laboratorios?aba=experimentos", "/laboratorios?aba=simulador",
         "/laboratorios?aba=ferramentas", "/laboratorios?aba=academia", "/financas", "/equipe", "/funcionarios/1", "/funcionarios/20?aba=perfil", "/funcionarios/20?aba=treinamento", "/funcionarios/20?aba=conversar", "/areas/copy", "/areas/auditoria", "/comunicacao", "/comunicacao?aba=reunioes", "/memoria", "/relatorios",
         "/governanca", "/governanca?aba=evolucao", "/governanca?aba=operacoes", "/configuracoes", "/configuracoes?aba=integracoes", "/configuracoes?aba=regras", "/configuracoes?aba=sistema", "/configuracoes?aba=conta"]


async def main(url, email, senha):
    falhas = 0
    async with async_playwright() as p:
        b = await p.chromium.launch(args=["--use-gl=angle", "--use-angle=swiftshader", "--enable-unsafe-swiftshader", "--ignore-gpu-blocklist"])
        for nome, w, h in (("computador", 1440, 900), ("celular", 390, 844)):
            c = await b.new_context(viewport={"width": w, "height": h}, is_mobile=w < 800, has_touch=w < 800, locale="pt-BR")
            r = await c.request.post(url + "/api/login", headers={"X-Lenix": "1"}, data={"email": email, "senha": senha}); assert r.ok, "login recusado"
            g = await c.new_page(); erros = []; g.on("pageerror", lambda e: erros.append(str(e))); g.on("console", lambda m: erros.append(m.text) if m.type == "error" else None)
            for t in TELAS:
                erros.clear(); await g.goto(url + t); await g.wait_for_timeout(3500 if t == "/" else 600)
                larg = await g.evaluate("document.documentElement.scrollWidth"); ruim = await g.evaluate(r"document.body.innerText.match(/undefined|NaN|\[object|Invalid Date|não abriu/)?.[0]")
                if t == "/" : ruim = ruim or (None if await g.evaluate("!!document.querySelector('.sede canvas, .planta')") else "sem prédio")
                if erros or larg > w or ruim: falhas += 1; print("FALHA", nome, t, larg, ruim, erros[:2])
            await c.close()
        await b.close()
    print(f"{len(TELAS)} telas em 2 formatos, {falhas} falha(s)"); return falhas

sys.exit(1 if asyncio.run(main(*sys.argv[1:4])) else 0)
