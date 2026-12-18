import { Component, lazy, Suspense, useCallback, useEffect, useRef, useState, type ReactNode } from "react";
import { ARTIFACT, Ctx, Link, api, go, useAsk, useLenix, useRoute, type State, type User } from "./lib";
import { Form, Icon, Load, Logo, Modal, Page } from "./ui";
import { Command, Panel, Projects, ProjectView, TaskView, Approvals, Notices } from "./pages/work";
import { Team, AgentView, UnitView, Talk, MemoryPage, Reports, Governance } from "./pages/company";
import { Clients, ClientView, Sales, FinancePage } from "./pages/business";
import { SocialPage, Growth } from "./pages/social";
import { Labs } from "./pages/labs";
import { Settings } from "./pages/settings";
import { Portal } from "./pages/portal";
const Hq = lazy(() => import("./pages/hq"));

const NAV: [string, [string, string, string][]][] = [
  ["Operação", [["/", "Sede", "sede"], ["/comando", "Comando", "comando"], ["/painel", "Painel", "painel"], ["/projetos", "Projetos", "projetos"], ["/aprovacoes", "Aprovações", "aprovacoes"]]],
  ["Negócio", [["/clientes", "Clientes", "clientes"], ["/comercial", "Comercial", "comercial"], ["/redes", "Redes sociais", "redes"], ["/crescimento", "Crescimento", "crescimento"], ["/laboratorios", "Laboratórios", "laboratorios"], ["/financas", "Finanças", "financas"]]],
  ["Empresa", [["/equipe", "Equipe", "equipe"], ["/comunicacao", "Comunicação", "comunicacao"], ["/memoria", "Memória", "memoria"], ["/relatorios", "Relatórios", "relatorios"], ["/governanca", "Governança", "governanca"], ["/configuracoes", "Configurações", "configuracoes"]]]];

class Guard extends Component<{ children: ReactNode; k: string }, { e: string }> {
  state = { e: "" }; static getDerivedStateFromError(e: Error) { return { e: e.message || "erro" }; }
  componentDidUpdate(p: { k: string }) { if (p.k !== this.props.k && this.state.e) this.setState({ e: "" }); }
  render() { return this.state.e ? <Page title="Esta tela não abriu"><p className="muted">O resto da LENIX continua funcionando. Detalhe técnico: {this.state.e}</p><p style={{ marginTop: 16 }}><button className="btn" onClick={() => location.reload()}>Recarregar</button></p></Page> : this.props.children; }
}

export default function App() {
  const [user, setUser] = useState<User | null | undefined>(undefined), [state, ss] = useState<State | null>(null), [se, setSe] = useState(""), [t, st] = useState<{ m: string; bad?: boolean } | null>(null), [boot, sb] = useState("");
  const live = useRef(false); live.current = !!state?.agentes.some(a => a.estado !== "livre" && a.estado !== "bloqueado");        // 5 s com gente trabalhando, 15 s com a empresa parada
  const path = useRoute().split("?")[0];
  const refresh = useCallback(() => { api<State>("/state").then(s => { ss(s); setSe(""); }).catch(e => setSe(e.message)); }, []);
  const start = () => { sb(""); api<User>("/me").then(setUser).catch(e => e.status === 401 ? setUser(null) : sb(e.message)); };
  useEffect(() => { start(); const f = () => { setUser(null); ss(null); }, w = (e: Event) => st({ m: (e as CustomEvent).detail, bad: true }); addEventListener("lenix:saiu", f); addEventListener("lenix:aviso", w); return () => { removeEventListener("lenix:saiu", f); removeEventListener("lenix:aviso", w); }; }, []);
  useEffect(() => { if (user?.role !== "owner") return; refresh(); let n = 0; const i = setInterval(() => { n++; if (!document.hidden && (live.current || n % 3 === 0)) refresh(); }, 5000), v = () => { if (!document.hidden) refresh(); }; document.addEventListener("visibilitychange", v); return () => { clearInterval(i); document.removeEventListener("visibilitychange", v); }; }, [user, refresh]);
  useEffect(() => { if (!t) return; const i = setTimeout(() => st(null), t.bad ? 8000 : 3500); return () => clearTimeout(i); }, [t]);
  const logout = () => api("/logout", "POST").finally(() => { setUser(null); ss(null); go("/"); });
  return <Ctx.Provider value={{ user: user || null, state, stateError: se, refresh, toast: (m, bad) => st({ m, bad }), logout }}>
    {user === undefined ? <div className="page"><Load error={boot} retry={start} /></div> : !user ? <Entry onIn={u => { setUser(u); if (u.role === "client") go("/portal"); else if (path.startsWith("/portal") || path === "/cadastro") go("/"); }} path={path} /> : user.role === "client" ? <Portal path={path} /> : <Owner path={path} />}
    {t && <div className={"toast" + (t.bad ? " bad" : "")} role={t.bad ? "alert" : "status"}>{t.m}</div>}<Asker />
  </Ctx.Provider>;
}

function Asker() {
  const [a, clear] = useAsk(), [v, sv] = useState(""); if (!a) return null; const done = (x: any) => { a.resolve(x); sv(""); clear(); };
  return <Modal title={a.input ? "Informe" : "Confirme"} onClose={() => done(a.input ? null : false)}><form className="stack" onSubmit={e => { e.preventDefault(); done(a.input ? v.trim() || null : true); }}><p>{a.msg}</p>{a.input && <input autoFocus aria-label={a.msg} value={v} onChange={e => sv(e.target.value)} />}<div className="row end"><button type="button" className="btn ghost" onClick={() => done(a.input ? null : false)}>Cancelar</button><button className="btn pri" autoFocus={!a.input}>{a.input ? "Confirmar" : "Sim, continuar"}</button></div></form></Modal>;
}

function Entry({ onIn, path }: { onIn: (u: User) => void; path: string }) {
  const [s, set] = useState<any>(null), [e, se] = useState(""), load = () => { se(""); api("/setup").then(set).catch(x => se(x.message)); }; useEffect(load, []); const reg = path === "/cadastro";
  const pw = { k: "senha", l: "Senha", t: "password", req: true } as const, em = { k: "email", l: "E-mail", t: "email", req: true } as const;
  return <main className="entry"><div className="pic" role="img" aria-label="Sede da LENIX à noite" /><div className="box"><div className="brand"><Logo s={42} /><span>LENIX<small>AI Marketing Corporation</small></span></div>
    {!s ? <Load error={e} retry={load} /> : !s.configurado ? <><div><h1>Assuma a presidência</h1><p className="sub">Crie o acesso do proprietário. Só existe um, e ele comanda a empresa inteira.</p></div><Form key="s" fields={[{ k: "nome", l: "Seu nome", req: true }, em, { ...pw, hint: "Pelo menos 10 caracteres." }, ...(s.exige_codigo ? [{ k: "codigo", l: "Código de instalação", req: true, hint: "É o valor de LENIX_SETUP_CODE na sua hospedagem." }] : [])]} submit="Criar acesso" onSubmit={async v => onIn(await api("/setup", "POST", v))} /></>
      : reg ? <><div><h1>Portal do cliente</h1><p className="sub">Crie a conta da sua empresa. A LENIX confere o cadastro antes de liberar os pedidos.</p></div><Form key="r" fields={[{ k: "empresa", l: "Empresa", req: true }, { k: "segmento", l: "Segmento", ph: "Ex.: cafeteria" }, { k: "site", l: "Site" }, { k: "nome", l: "Seu nome", req: true }, em, { ...pw, hint: "Pelo menos 10 caracteres." }]} submit="Criar conta" onSubmit={async v => onIn(await api("/register", "POST", v))} /><p>Já tem conta? <Link to="/">Entrar</Link></p></>
        : <><div><h1>Entrar</h1></div><Form key="l" fields={[em, pw]} submit="Entrar" onSubmit={async v => onIn(await api("/login", "POST", v))} />{!ARTIFACT && <p>É cliente e ainda não tem conta? <Link to="/cadastro">Criar conta</Link></p>}</>}</div></main>;
}

function Owner({ path }: { path: string }) {
  const { state, user, logout, stateError } = useLenix(), [menu, sm] = useState(false), ap = state?.contagem.aprovacoes || 0, av = state?.contagem.avisos || 0; useEffect(() => sm(false), [path]);
  const on = (p: string) => p === "/" ? path === "/" : path.startsWith(p) || (p === "/projetos" && path.startsWith("/tarefas")) || (p === "/equipe" && /^\/(funcionarios|areas)/.test(path)), badge = (p: string) => p === "/aprovacoes" && ap ? <b aria-label={`${ap} pendentes`}>{ap}</b> : null;
  const seg = path.split("/").filter(Boolean), id = Number(seg[1]);
  let v: ReactNode; switch (seg[0]) {
    case undefined: v = <Suspense fallback={<div className="page"><Load /></div>}><Hq /></Suspense>; break; case "comando": v = <Command />; break; case "painel": v = <Panel />; break; case "projetos": v = id ? <ProjectView id={id} /> : <Projects />; break; case "tarefas": v = <TaskView id={id} />; break; case "aprovacoes": v = <Approvals />; break; case "avisos": v = <Notices />; break;
    case "clientes": v = id ? <ClientView id={id} /> : <Clients />; break; case "comercial": v = <Sales />; break; case "redes": v = <SocialPage />; break; case "crescimento": v = <Growth />; break; case "laboratorios": v = <Labs />; break; case "financas": v = <FinancePage />; break;
    case "equipe": v = <Team />; break; case "funcionarios": v = <AgentView id={id} />; break; case "areas": v = <UnitView slug={seg[1]} />; break; case "comunicacao": v = <Talk />; break; case "memoria": v = <MemoryPage />; break; case "relatorios": v = <Reports id={id} />; break; case "governanca": v = <Governance />; break; case "configuracoes": v = <Settings />; break;
    default: v = <Page title="Endereço não encontrado"><Link to="/" className="btn">Voltar à sede</Link></Page>; }
  return <div className="shell"><nav className="nav" aria-label="Principal"><Link to="/" className="brand"><Logo /><span>LENIX<small>AI Marketing Corporation</small></span></Link>
    {NAV.map(([g, it]) => <div key={g}><h2>{g}</h2>{it.map(([p, l, i]) => <Link key={p} to={p} className="item" aria-current={on(p) ? "page" : undefined}><Icon n={i} />{l}{badge(p)}</Link>)}</div>)}
    <div className="foot"><div>{user?.name}<br /><small>Proprietário</small></div><Link to="/avisos" className="ico" aria-label={`Avisos: ${av} não lidos`} style={{ position: "relative", color: av ? "var(--atento)" : undefined }}><Icon n="avisos" /></Link><button className="ico" aria-label="Sair" onClick={logout}><Icon n="sair" /></button></div></nav>
    <main style={{ minWidth: 0 }}>{stateError && <div className="page" style={{ paddingBottom: 0 }}><div className="banner" role="alert"><Icon n="alerta" /><p>{stateError}</p></div></div>}<Guard k={path}>{v}</Guard></main>
    <nav className="tabbar" aria-label="Atalhos">{([["/", "Sede", "sede"], ["/comando", "Comando", "comando"], ["/projetos", "Projetos", "projetos"], ["/aprovacoes", "Aprovações", "aprovacoes"]] as const).map(([p, l, i]) => <Link key={p} to={p} aria-current={on(p) && !menu ? "page" : undefined} onClick={() => sm(false)}><Icon n={i} s={22} />{l}{badge(p)}</Link>)}<button onClick={() => sm(!menu)} aria-expanded={menu} aria-current={menu ? "page" : undefined}><Icon n={menu ? "fechar" : "menu"} s={22} />Menu{av > 0 && <b>{av}</b>}</button></nav>
    {menu && <div className="sheet"><div className="row between" style={{ marginBottom: 18 }}><div className="brand" style={{ padding: 0 }}><Logo /><span>LENIX</span></div><button className="btn sm" onClick={logout}><Icon n="sair" s={17} />Sair</button></div><div className="grid3"><Link to="/avisos"><Icon n="avisos" s={24} />Avisos{av ? ` (${av})` : ""}</Link>{NAV.flatMap(([, i]) => i).filter(([p]) => !["/", "/comando", "/projetos", "/aprovacoes"].includes(p)).map(([p, l, i]) => <Link key={p} to={p}><Icon n={i} s={24} />{l}</Link>)}</div></div>}</div>;
}
