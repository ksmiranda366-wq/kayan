// Junta a versão página: interface compilada + ponte + código Python do servidor em um único JSON.
import fs from "node:fs"; import path from "node:path"; import { fileURLToPath } from "node:url";
const here = path.dirname(fileURLToPath(import.meta.url)), out = path.join(here, "..", "dist-pagina"), back = path.join(here, "..", "..", "backend");
const files = {};
const add = (dir, prefix, keep) => { for (const e of fs.readdirSync(dir, { withFileTypes: true })) { const f = path.join(dir, e.name), rel = prefix + e.name; if (e.isDirectory()) { if (e.name !== "__pycache__") add(f, rel + "/", keep); } else if (keep(e.name)) files[rel] = /\.(ttf|png|woff2?)$/.test(e.name) ? { b64: fs.readFileSync(f).toString("base64") } : fs.readFileSync(f, "utf8"); } };
add(path.join(back, "app"), "app/", n => /\.(py|ttf)$/.test(n));
add(path.join(here, "multipart"), "", n => n.endsWith(".py"));       // python-multipart, que o Pyodide não traz
fs.writeFileSync(path.join(out, "py.json"), JSON.stringify(files));
fs.copyFileSync(path.join(here, "ponte.js"), path.join(out, "ponte.js"));
fs.mkdirSync(path.join(out, "py"), { recursive: true });
for (const f of fs.readdirSync(path.join(here, "py"))) {                          // .whl e .zip viram base64 em .txt (tipos que a página do Claude serve)
  const src = path.join(here, "py", f);
  if (/\.(whl|zip)$/.test(f)) fs.writeFileSync(path.join(out, "py", f + ".txt"), fs.readFileSync(src).toString("base64"));
  else fs.copyFileSync(src, path.join(out, "py", f));
}       // Pyodide 0.29.3 e os pacotes, conferidos pelo sha256 do pyodide-lock.json
console.log(`py.json: ${Object.keys(files).length} arquivos, ${(fs.statSync(path.join(out, "py.json")).size / 1024).toFixed(0)} KB`);
