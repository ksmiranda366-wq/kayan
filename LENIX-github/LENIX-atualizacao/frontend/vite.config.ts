import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
// O Three.js fica em um pacote separado: só é baixado quando o prédio 3D é aberto.
// "npm run pagina" gera a versão que roda como página do Claude (servidor Python dentro do navegador).
export default defineConfig(({ mode }) => {
  const page = mode === "pagina";
  return {
    plugins: [react(), page && {
      name: "pagina",
      transformIndexHtml: (h: string) => h.replace(/<link rel="(manifest|apple-touch-icon|icon)"[^>]*>\n?/g, "").replace(/<meta name="apple-mobile[^>]*>/g, "")
        .replace("<title>LENIX AI Marketing Corporation</title>", '<title>LENIX AI Marketing Corporation</title>\n<meta name="claude:search" content="Sede digital de uma agência de marketing com equipe de inteligência artificial: prédio 3D de 12 andares, centro de comando, projetos, clientes, redes sociais e finanças. O sistema inteiro roda no navegador e usa o Claude como cérebro da equipe. Lembra um painel de gestão empresarial com um escritório virtual.">')
        .replace('<div id="root"></div>', '<div id="root"></div><script src="./ponte.js"></script>'),
    }],
    base: page ? "./" : "/",
    define: page ? { "import.meta.env.VITE_ARTIFACT": JSON.stringify("1") } : {},
    publicDir: page ? false : "public",
    build: { target: "es2021", chunkSizeWarningLimit: 900, outDir: page ? "dist-pagina" : "dist" },
    server: { proxy: { "/api": process.env.LENIX_API || "http://127.0.0.1:8000", "/midia": "http://127.0.0.1:8000" } },
  };
});
