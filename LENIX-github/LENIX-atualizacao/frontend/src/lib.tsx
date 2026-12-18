export const ARTIFACT = import.meta.env.VITE_ARTIFACT === "1";      // rodando como página do Claude
import { createContext, useCallback, useContext, useEffect, useRef, useState, type ReactNode } from "react";

// ---------- servidor ----------
export class ApiError extends Error { constructor(m: string, public status: number) { super(m); } }
export async function api<T = any>(path: string, method = "GET", body?: unknown): Promise<T> {
  const form = body instanceof FormData; let r: Response;
  try { r = await fetch("/api" + path, { method, credentials: "same-origin", headers: { "X-Lenix": "1", ...(body && !form ? { "Content-Type": "application/json" } : {}) }, body: form ? body : body ? JSON.stringify(body) : undefined }); }
  catch { throw new ApiError("Sem conexão com o servidor. Verifique a internet; na hospedagem gratuita, ele pode levar cerca de um minuto para acordar.", 0); }
  const j = await r.json().catch(() => ({}));
  if (!r.ok) { if (r.status === 401 && path !== "/me" && path !== "/login") window.dispatchEvent(new Event("lenix:saiu")); throw new ApiError(typeof j.detail === "string" ? j.detail : `O servidor respondeu ${r.status}.`, r.status); }
  return j as T;
}

/** Busca com atualização periódica. Pausa quando a aba está oculta, para poupar o plano gratuito. */
export function useApi<T = any>(path: string | null, every = 0) {
  const [data, set] = useState<T | null>(null), [error, setErr] = useState<string>(""), cur = useRef(path);
  const load = useCallback(async () => {
    if (!path) return;
    try { const d = await api<T>(path); if (cur.current === path) { set(d); setErr(""); } } catch (e) { if (cur.current === path) setErr((e as Error).message); }
  }, [path]);
  useEffect(() => {
    cur.current = path; set(null); setErr(""); load(); if (!every) return;
    const t = setInterval(() => { if (!document.hidden) load(); }, every), v = () => { if (!document.hidden) load(); };
    document.addEventListener("visibilitychange", v); return () => { clearInterval(t); document.removeEventListener("visibilitychange", v); };
  }, [path, every, load]);
  return { data, error, reload: load, set };
}

// ---------- rotas ----------
let mem = "/";
export const here = () => ARTIFACT ? mem : location.pathname + location.search;
export function go(to: string, replace = false) {
  if (to === here()) return;
  if (ARTIFACT) { if (!replace) hist.push(mem); mem = to; } else history[replace ? "replaceState" : "pushState"](null, "", to);
  window.dispatchEvent(new Event("lenix:rota"));
}
const hist: string[] = [];
export const back = () => { if (ARTIFACT) { mem = hist.pop() || "/"; window.dispatchEvent(new Event("lenix:rota")); } else history.back(); };
export function useRoute() {
  const [p, set] = useState(here());
  useEffect(() => { const f = () => set(here()); addEventListener("popstate", f); addEventListener("lenix:rota", f); return () => { removeEventListener("popstate", f); removeEventListener("lenix:rota", f); }; }, []);
  return p;
}
export function Link({ to, className, children, ...r }: { to: string; className?: string; children: ReactNode } & React.AnchorHTMLAttributes<HTMLAnchorElement>) {
  return <a href={to} className={className} {...r} onClick={e => { r.onClick?.(e); if (e.metaKey || e.ctrlKey || e.shiftKey || e.defaultPrevented) return; e.preventDefault(); go(to); window.scrollTo(0, 0); }}>{children}</a>;
}
/** Aba atual guardada no endereço: voltar no navegador funciona e o link pode ser compartilhado. */
export function useTab<T extends string>(tabs: readonly T[]): [T, (t: T) => void] {
  const r = useRoute(), q = new URLSearchParams(r.split("?")[1] || "").get("aba") as T | null;
  return [q && tabs.includes(q) ? q : tabs[0], t => go(`${here().split("?")[0]}?aba=${t}`, true)];
}

/** Abre ou baixa um arquivo do servidor. Na página do Claude, a ponte entrega pelo recurso de downloads. */
export function openFile(url: string) { const w = window as any; if (w.lenixDownload) w.lenixDownload(url); else window.open(url); }

/** Confirmação e texto pedidos dentro da página: o navegador da página do Claude bloqueia confirm e prompt. */
type Ask = { msg: string; input?: boolean; resolve: (v: any) => void };
let askers: ((a: Ask | null) => void)[] = [];
export const ask = (msg: string): Promise<boolean> => new Promise(resolve => askers.forEach(f => f({ msg, resolve })));
export const askText = (msg: string): Promise<string | null> => new Promise(resolve => askers.forEach(f => f({ msg, input: true, resolve })));
export function useAsk() { const [a, set] = useState<Ask | null>(null); useEffect(() => { askers.push(set); return () => { askers = askers.filter(f => f !== set); }; }, []); return [a, () => set(null)] as const; }

// ---------- formato ----------
const TZ = Intl.DateTimeFormat().resolvedOptions().timeZone;
export const num = (v: number | null | undefined) => v == null ? "sem dados" : v.toLocaleString("pt-BR");
export const brl = (c: number | null | undefined) => ((c || 0) / 100).toLocaleString("pt-BR", { style: "currency", currency: "BRL" });
export const day = (s?: string | null) => !s ? "" : s.length === 10 ? s.split("-").reverse().join("/") : new Date(s).toLocaleDateString("pt-BR", { timeZone: TZ });
export const when = (s?: string | null) => !s ? "" : new Date(s).toLocaleString("pt-BR", { day: "2-digit", month: "2-digit", hour: "2-digit", minute: "2-digit", timeZone: TZ });
export const ago = (s?: string | null) => { if (!s) return ""; const m = Math.round((Date.now() - +new Date(s)) / 60000); return m < 1 ? "agora" : m < 60 ? `há ${m} min` : m < 1440 ? `há ${Math.round(m / 60)} h` : `há ${Math.round(m / 1440)} d`; };
export const size = (b: number) => b > 1048576 ? `${(b / 1048576).toFixed(1)} MB` : `${Math.max(1, Math.round(b / 1024))} KB`;
export const cls = (...x: (string | false | null | undefined)[]) => x.filter(Boolean).join(" ");

export const STATUS: Record<string, [string, string]> = {
  livre: ["Livre", "n"], fila: ["Na fila", "i"], trabalhando: ["Trabalhando", "g"], revisando: ["Revisando", "g"], reuniao: ["Em reunião", "g"], treinando: ["Em treinamento", "g"], bloqueado: ["Bloqueado", "w"],
  executando: ["Executando", "g"], revisao: ["Em revisão", "i"], ajustes: ["Em ajustes", "i"], auditoria: ["Em auditoria", "i"], aprovacao: ["Aguarda aprovação", "w"], concluida: ["Concluída", "g"], bloqueada: ["Bloqueada", "w"], falhou: ["Falhou", "b"], cancelada: ["Cancelada", "n"],
  ativo: ["Ativo", "g"], aguardando: ["Aguarda configuração", "w"], concluido: ["Concluído", "g"], cancelado: ["Cancelado", "n"], pendente: ["Pendente", "w"], pausado: ["Pausado", "n"], encerrado: ["Encerrado", "n"], aprovado: ["Aprovado", "g"], recusado: ["Recusado", "b"],
  conectada: ["Conectada", "g"], manual: ["Registro manual", "i"], erro: ["Erro", "b"], rascunho: ["Rascunho", "n"], programado: ["Programado", "i"], publicado: ["Publicado", "g"], respondida: ["Respondida", "g"], aprovada: ["Aprovada", "g"], ignorada: ["Ignorada", "n"],
  ok: ["Funcionando", "g"], nao_testado: ["Não testado", "n"], limite: ["Limite atingido", "w"], planejado: ["Planejado", "n"], rodando: ["Coletando dados", "i"], inconclusivo: ["Inconclusivo", "w"], conclusivo: ["Conclusivo", "g"], hipotese: ["Hipótese", "n"], em_teste: ["Em teste", "i"], comprovado: ["Comprovado", "g"], descartado: ["Descartado", "n"],
  andamento: ["Em andamento", "g"], aguardando_ia: ["Aguarda IA", "w"], validado: ["Validado", "g"], reprovado: ["Reprovado", "b"], agendada: ["Agendada", "i"], encerrada: ["Encerrada", "n"], aberto: ["Aberto", "w"], respondido: ["Respondido", "i"], resolvido: ["Resolvido", "g"],
  proposta: ["Proposta", "w"], executada: ["Executada", "g"], recusada: ["Recusada", "n"], revertida: ["Revertida", "n"], avaliado: ["Avaliado", "i"], instalado: ["Instalado", "g"], desligada: ["Desligada", "n"], testado: ["Testado", "i"], rejeitado: ["Rejeitado", "b"], baixo: ["Risco baixo", "g"], medio: ["Risco médio", "w"], alto: ["Risco alto", "b"],
  normal: ["Normal", "g"], atencao: ["Atenção", "w"], critica: ["Crítica", "b"], alta: ["Alta", "b"], media: ["Média", "w"], baixa: ["Baixa", "n"], plano: ["Plano", "n"], ativa: ["Ativa", "g"], pausada: ["Pausada", "n"] };

// ---------- sessão, estado da empresa e avisos ----------
export type User = { id: number; email: string; name: string; role: "owner" | "client"; client_id: number | null };
export type Agent = { id: number; codigo: string; nome: string; cargo: string; unidade: string; diretor: boolean; estado: string; tarefa: { id: number; titulo: string } | null; abertas: number };
export type Unit = { slug: string; name: string; floor: number; kind: string; mission: string };
export type State = { unidades: Unit[]; agentes: Agent[]; ia: boolean; autonomia: boolean; contagem: { aprovacoes: number; avisos: number; tarefas: Record<string, number>; projetos: number; clientes: number }; agora: string };
export const Ctx = createContext<{ user: User | null; state: State | null; stateError: string; refresh: () => void; toast: (m: string, bad?: boolean) => void; logout: () => void }>(null as any);
export const useLenix = () => useContext(Ctx);

/** Executa uma ação com aviso de sucesso ou erro e trava de clique duplo. */
export function useAct() {
  const { toast, refresh } = useLenix(); const [busy, set] = useState(false);
  const act = async (f: () => Promise<any>, okMsg = "") => { if (busy) return; set(true); try { const r = await f(); if (okMsg) toast(okMsg); refresh(); return r ?? true; } catch (e) { toast((e as Error).message, true); } finally { set(false); } };
  return { act, busy };
}
