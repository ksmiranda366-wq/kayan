import { useEffect, useId, useRef, useState, type ReactNode } from "react";
import { STATUS, cls, num, openFile, size } from "./lib";

export const Logo = ({ s = 34 }: { s?: number }) => <svg width={s} height={s} viewBox="8 8 48 48" aria-hidden><defs><linearGradient id="lg" x1="0" y1="0" x2="1" y2="1"><stop stopColor="#B5E0FF" /><stop offset="1" stopColor="#2D7DFF" /></linearGradient></defs><path d="M19 12h9l-4 25c-.6 4 1 6 5 6h13l-1.500 9H25c-9 0-13-5-11.600-13.500Z" fill="url(#lg)" /><path d="M36 18h9l-2.600 16h9L50 41H32.400Z" fill="#2D7DFF" /></svg>;

const I: Record<string, string> = {
  sede: "M5 21V4l9-2v19M14 9l5 2v10M3 21h18M8 7h3M8 11h3M8 15h3", comando: "M4 5h16v11H9l-5 4zM8 9h8M8 12h5", painel: "M4 13h4v7H4zM10 8h4v12h-4zM16 4h4v16h-4z", projetos: "M4 6h6l2 2h8v11H4zM4 11h16", aprovacoes: "M9 12l2 2 4-5M12 3l8 3v6c0 5-3.500 8-8 9-4.500-1-8-4-8-9V6z",
  clientes: "M8 11a3 3 0 100-6 3 3 0 000 6zM2 20c0-4 3-6 6-6s6 2 6 6M16 5a3 3 0 010 6M17 14c3 0 5 2 5 6", comercial: "M3 17l6-6 4 4 8-9M15 6h6v6", redes: "M7 12a2.500 2.500 0 11-5 0 2.500 2.500 0 015 0zM21 5a2.500 2.500 0 11-5 0 2.500 2.500 0 015 0zM21 19a2.500 2.500 0 11-5 0 2.500 2.500 0 015 0zM7 11l9-5M7 13l9 5", crescimento: "M12 21V4M5 11l7-7 7 7M5 20h14", laboratorios: "M9 3h6M10 3v6l-6 10c-.5 1 0 2 1 2h14c1 0 1.500-1 1-2L14 9V3M7 15h10",
  financas: "M3 7h18v11H3zM12 15a2.500 2.500 0 100-5 2.500 2.500 0 000 5zM6 10v5M18 10v5", equipe: "M12 8a3 3 0 100-6 3 3 0 000 6zM5 22v-4c0-4 3-6 7-6s7 2 7 6v4M9 22v-4M15 22v-4", comunicacao: "M3 4h13v9H8l-5 4zM19 8h2v12l-4-3h-7v-2", memoria: "M12 4c5 0 8 1.300 8 3s-3 3-8 3-8-1.300-8-3 3-3 8-3zM4 7v10c0 1.700 3 3 8 3s8-1.300 8-3V7M4 12c0 1.700 3 3 8 3s8-1.300 8-3", relatorios: "M6 2h9l4 4v16H6zM14 2v5h5M9 12h7M9 16h7", governanca: "M12 3v18M5 21h14M5 7h14M5 7l-3 7h6zM19 7l-3 7h6z", configuracoes: "M4 7h10M18 7h2M4 17h2M10 17h10M16 9a2 2 0 100-4 2 2 0 000 4zM8 19a2 2 0 100-4 2 2 0 000 4z",
  avisos: "M6 17V11a6 6 0 0112 0v6l2 2H4zM10 21h4", menu: "M4 7h16M4 12h16M4 17h16", fechar: "M6 6l12 12M18 6L6 18", voltar: "M15 5l-7 7 7 7", mais: "M12 5v14M5 12h14", enviar: "M4 12l16-8-6 16-3-7z", baixar: "M12 4v11M7 11l5 5 5-5M5 20h14", sair: "M14 4h5v16h-5M4 12h10M11 8l4 4-4 4", alerta: "M12 3l10 18H2zM12 10v5M12 18v.5", check: "M5 12l5 5L20 7", play: "M8 5l11 7-11 7z", relogio: "M12 21a9 9 0 100-18 9 9 0 000 18zM12 7v5l3 2", ponto: "M12 15a3 3 0 100-6 3 3 0 000 6z", subir: "M6 15l6-6 6 6", descer: "M6 9l6 6 6-6" };
export const Icon = ({ n, s = 20 }: { n: string; s?: number }) => <svg width={s} height={s} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.700" strokeLinecap="round" strokeLinejoin="round" aria-hidden><path d={I[n] || I.ponto} /></svg>;

export const Chip = ({ s, children }: { s: string; children?: ReactNode }) => { const [t, c] = STATUS[s] || [s, "n"]; return <span className={cls("chip", "c-" + c)}><Icon n={{ g: "check", w: "alerta", b: "alerta", i: "relogio", n: "ponto" }[c]!} s={13} />{children || t}</span>; };
export const Page = ({ title, sub, actions, children }: { title: ReactNode; sub?: ReactNode; actions?: ReactNode; children: ReactNode }) => <div className="page"><header className="page-h"><div><h1>{title}</h1>{sub && <p className="sub">{sub}</p>}</div>{actions && <div className="row">{actions}</div>}</header>{children}</div>;
export const Sec = ({ title, actions, children, className }: { title?: ReactNode; actions?: ReactNode; children: ReactNode; className?: string }) => <section className={cls("sec", className)}>{(title || actions) && <div className="sec-h">{title && <h2>{title}</h2>}{actions && <div className="row">{actions}</div>}</div>}{children}</section>;
export const Empty = ({ children, action }: { children: ReactNode; action?: ReactNode }) => <div className="empty"><p>{children}</p>{action}</div>;
export const Load = ({ error, retry }: { error?: string; retry?: () => void }) => error ? <div className="empty"><p>{error}</p>{retry && <button className="btn" onClick={retry}>Tentar de novo</button>}</div> : <div className="loading" role="status"><i /><span>Carregando</span></div>;
export function Tabs<T extends string>({ tabs, value, set }: { tabs: readonly (readonly [T, string, number?])[]; value: T; set: (t: T) => void }) { return <div className="tabs" role="tablist">{tabs.map(([k, l, n]) => <button key={k} role="tab" aria-selected={k === value} onClick={() => set(k)}>{l}{n ? <b>{n}</b> : null}</button>)}</div>; }
export const Stat = ({ label, value, note }: { label: string; value: ReactNode; note?: ReactNode }) => <div className="stat"><span>{label}</span><strong>{value}</strong>{note && <small>{note}</small>}</div>;
export const Bar = ({ v, label }: { v: number; label?: string }) => <div className="bar" role="progressbar" aria-valuenow={v} aria-valuemin={0} aria-valuemax={100} aria-label={label || "Progresso"}><i style={{ width: `${Math.min(100, v)}%` }} /></div>;

export function Modal({ title, onClose, children, wide }: { title: string; onClose: () => void; children: ReactNode; wide?: boolean }) {
  const r = useRef<HTMLDialogElement>(null), id = useId();
  useEffect(() => { const d = r.current!; if (!d.open) d.showModal(); return () => d.close(); }, []);
  return <dialog ref={r} className={cls("modal", wide && "wide")} aria-labelledby={id} onCancel={e => { e.preventDefault(); onClose(); }} onMouseDown={e => { if (e.target === r.current) onClose(); }}><div className="modal-in"><header><h2 id={id}>{title}</h2><button className="ico" aria-label="Fechar" onClick={onClose}><Icon n="fechar" /></button></header>{children}</div></dialog>;
}

export type F = { k: string; l: string; t?: "text" | "area" | "select" | "number" | "money" | "date" | "datetime" | "email" | "password" | "check" | "list"; o?: readonly (readonly [string | number, string])[]; req?: boolean; hint?: string; ph?: string; rows?: number; full?: boolean };
/** Formulário a partir de uma descrição de campos. Dinheiro entra em reais e sai em centavos. */
export function Form({ fields, value = {}, submit, onSubmit, onCancel }: { fields: F[]; value?: Record<string, any>; submit: string; onSubmit: (v: any) => Promise<any>; onCancel?: () => void }) {
  const init = () => Object.fromEntries(fields.map(f => { const v = value[f.k]; return [f.k, f.t === "money" ? (v ? (v / 100).toFixed(2).replace(".", ",") : "") : f.t === "list" ? (v || []).join(", ") : f.t === "datetime" && v ? new Date(+new Date(v) - new Date().getTimezoneOffset() * 60000).toISOString().slice(0, 16) : f.t === "check" ? !!v : v ?? (f.t === "select" && f.req ? f.o?.[0]?.[0] ?? "" : "")]; }));
  const [v, set] = useState<Record<string, any>>(init), [busy, sb] = useState(false), [err, se] = useState(""), id = useId();
  const send = async (e: React.FormEvent) => {
    e.preventDefault(); if (busy) return; const out: Record<string, any> = {};
    for (const f of fields) { const x = v[f.k]; if (f.t === "money") { const n = x === "" ? 0 : Math.round(parseFloat(String(x).replace(/\./g, "").replace(",", ".")) * 100); if (Number.isNaN(n)) return se(`Valor inválido em ${f.l}.`); out[f.k] = n; } else if (f.t === "list") out[f.k] = String(x).split(",").map(s => s.trim()).filter(Boolean); else if (f.t === "datetime") out[f.k] = x ? new Date(x).toISOString() : ""; else if (f.t === "number") out[f.k] = x === "" ? null : Number(x); else out[f.k] = x; }
    sb(true); se(""); try { await onSubmit(out); } catch (e) { se((e as Error).message); } finally { sb(false); }
  };
  return <form className="form" onSubmit={send}>{fields.map(f => { const fid = `${id}-${f.k}`, c = { id: fid, required: f.req, value: v[f.k], placeholder: f.ph, "aria-describedby": f.hint ? fid + "h" : undefined, onChange: (e: any) => set({ ...v, [f.k]: e.target.value }) };
    if (f.t === "check") return <label key={f.k} className="check full"><input type="checkbox" checked={v[f.k]} onChange={e => set({ ...v, [f.k]: e.target.checked })} /><span>{f.l}{f.hint && <small>{f.hint}</small>}</span></label>;
    return <div key={f.k} className={cls("field", (f.t === "area" || f.full) && "full")}><label htmlFor={fid}>{f.l}{!f.req && f.t !== "select" ? <em> (opcional)</em> : null}</label>{f.t === "area" ? <textarea rows={f.rows || 4} {...c} /> : f.t === "select" ? <select {...c}>{!f.req && <option value="">Nenhum</option>}{f.o!.map(([a, b]) => <option key={a} value={a}>{b}</option>)}</select> : <input type={({ money: "text", list: "text", datetime: "datetime-local" } as any)[f.t || "text"] || f.t || "text"} inputMode={f.t === "money" ? "decimal" : undefined} autoComplete={f.t === "password" ? "new-password" : undefined} {...c} />}{f.hint && <small id={fid + "h"}>{f.hint}</small>}</div>; })}
    {err && <p className="err full" role="alert">{err}</p>}<div className="row full end">{onCancel && <button type="button" className="btn ghost" onClick={onCancel}>Cancelar</button>}<button className="btn pri" disabled={busy}>{busy ? "Aguarde" : submit}</button></div></form>;
}

/** Markdown enxuto e seguro: tudo vira elemento React, nunca HTML bruto. */
function inline(t: string): ReactNode[] {
  const out: ReactNode[] = []; let i = 0, k = 0; const rx = /\*\*(.+?)\*\*|`([^`]+)`|\[([^\]]+)\]\((https?:\/\/[^\s)]+)\)|(?<![\w*])[_*]([^_*\n]+)[_*](?![\w*])/g; let m;
  while ((m = rx.exec(t))) { if (m.index > i) out.push(t.slice(i, m.index)); out.push(m[1] ? <strong key={k++}>{inline(m[1])}</strong> : m[2] ? <code key={k++}>{m[2]}</code> : m[3] ? <a key={k++} href={m[4]} target="_blank" rel="noopener noreferrer">{m[3]}</a> : <em key={k++}>{m[5]}</em>); i = m.index + m[0].length; }
  out.push(t.slice(i)); return out;
}
export function Md({ children }: { children: string }) {
  const L = (children || "").replace(/\r/g, "").split("\n"), out: ReactNode[] = []; let i = 0, k = 0;
  while (i < L.length) {
    const l = L[i];
    if (!l.trim()) { i++; continue; }
    let m = l.match(/^(#{1,5})\s+(.*)/); if (m) { const H = (["h3", "h3", "h4", "h5", "h5"] as const)[m[1].length - 1]; out.push(<H key={k++}>{inline(m[2])}</H>); i++; continue; }
    if (/^(-{3,}|\*{3,})$/.test(l.trim())) { out.push(<hr key={k++} />); i++; continue; }
    if (/^\s*\|/.test(l)) { const r: string[][] = []; while (i < L.length && /^\s*\|/.test(L[i])) { const c = L[i].trim().replace(/^\||\|$/g, "").split("|").map(x => x.trim()); if (!c.every(x => /^:?-+:?$/.test(x))) r.push(c); i++; } out.push(<div className="scroll" key={k++}><table><thead><tr>{r[0].map((c, j) => <th key={j}>{inline(c)}</th>)}</tr></thead><tbody>{r.slice(1).map((x, a) => <tr key={a}>{x.map((c, j) => <td key={j}>{inline(c)}</td>)}</tr>)}</tbody></table></div>); continue; }
    if (/^\s*([-*•]|\d+[.)])\s+/.test(l)) { const ol = /^\s*\d/.test(l), it: string[] = []; while (i < L.length && /^\s*([-*•]|\d+[.)])\s+/.test(L[i])) it.push(L[i++].replace(/^\s*([-*•]|\d+[.)])\s+/, "")); const T = ol ? "ol" : "ul"; out.push(<T key={k++}>{it.map((x, j) => <li key={j}>{inline(x)}</li>)}</T>); continue; }
    const p: string[] = []; while (i < L.length && L[i].trim() && !/^(#{1,5}\s|\s*\||\s*([-*•]|\d+[.)])\s+|-{3,}$)/.test(L[i])) p.push(L[i++]); if (!p.length) p.push(L[i++]); out.push(<p key={k++}>{p.map((x, j) => <span key={j}>{j > 0 && <br />}{inline(x)}</span>)}</p>);
  }
  return <div className="md">{out}</div>;
}

export function Files({ list, onDelete }: { list: any[]; onDelete?: (id: number) => void }) {
  const [open, so] = useState<any>(null);
  return <><div className="files">{list.map(f => { const u = `/api/file/${f.id}`, im = f.mime.startsWith("image/"), vd = f.mime.startsWith("video/"); return <figure key={f.id}><button className="thumb" aria-label={`Abrir ${f.name}`} onClick={() => im || vd ? so(f) : openFile(u + "?download=1")}>{im ? <img src={u} alt="" loading="lazy" /> : <Icon n={vd ? "play" : "relatorios"} s={30} />}{vd && <span>Vídeo</span>}</button><figcaption><span title={f.name}>{f.name}</span><small>{size(f.size)}</small><a className="ico" href={u + "?download=1"} aria-label={`Baixar ${f.name}`}><Icon n="baixar" s={17} /></a>{onDelete && <button className="ico" aria-label={`Excluir ${f.name}`} onClick={() => onDelete(f.id)}><Icon n="fechar" s={16} /></button>}</figcaption></figure>; })}</div>
    {open && <Modal title={open.name} onClose={() => so(null)} wide>{open.mime.startsWith("video/") ? <video src={`/api/file/${open.id}`} controls autoPlay playsInline className="media" /> : <img src={`/api/file/${open.id}`} alt={open.name} className="media" />}</Modal>}</>;
}

// ---------- gráficos ----------
function useW(): [React.RefObject<HTMLElement | null>, number] { const r = useRef<HTMLElement>(null), [w, set] = useState(600); useEffect(() => { if (!r.current) return; const o = new ResizeObserver(e => set(Math.max(240, Math.round(e[0].contentRect.width)))); o.observe(r.current); return () => o.disconnect(); }, []); return [r, w]; }
/** Linha de uma série, com leitura por ponteiro ou teclado e tabela equivalente. */
export function Line({ data, label }: { data: { x: string; y: number }[]; label: string }) {
  const [h, sh] = useState<number | null>(null), [fr, W] = useW(), H = 200, L = 58, R = 12, T = 14, B = 26; if (data.length < 2) return <p className="muted" ref={fr as any}>São necessárias duas medições para desenhar o gráfico.</p>;
  const ys = data.map(d => d.y); let lo = Math.min(...ys), hi = Math.max(...ys); const pad = (hi - lo) * .12 || Math.max(1, hi * .02); lo = Math.max(0, lo - pad); hi += pad;
  const t = data.map(d => +new Date(d.x)), X = (i: number) => L + (W - L - R) * (t[i] - t[0]) / (t[t.length - 1] - t[0] || 1), Y = (v: number) => T + (H - T - B) * (1 - (v - lo) / (hi - lo)), f = (s: string) => s.split("-").reverse().slice(0, 2).join("/"), tk = [0, .5, 1].map(p => lo + (hi - lo) * p), at = h == null ? null : data[h];
  const mv = (e: React.PointerEvent<SVGSVGElement>) => { const b = e.currentTarget.getBoundingClientRect(), px = (e.clientX - b.left) / b.width * W; let k = 0; for (let i = 1; i < data.length; i++) if (Math.abs(X(i) - px) < Math.abs(X(k) - px)) k = i; sh(k); };
  return <figure className="chart" ref={fr as any}><figcaption>{label}{at && <b>{f(at.x)}: {num(at.y)}</b>}</figcaption><svg viewBox={`0 0 ${W} ${H}`} role="img" aria-label={`${label}: de ${num(ys[0])} para ${num(ys[ys.length - 1])}`} tabIndex={0} onPointerMove={mv} onPointerLeave={() => sh(null)} onKeyDown={e => { if (e.key === "ArrowRight") sh(Math.min(data.length - 1, (h ?? -1) + 1)); if (e.key === "ArrowLeft") sh(Math.max(0, (h ?? data.length) - 1)); }}>
    {tk.map(v => <g key={v}><line x1={L} x2={W - R} y1={Y(v)} y2={Y(v)} className="grid" /><text x={L - 8} y={Y(v) + 4} textAnchor="end">{num(Math.round(v))}</text></g>)}<text x={L} y={H - 6}>{f(data[0].x)}</text><text x={W - R} y={H - 6} textAnchor="end">{f(data[data.length - 1].x)}</text>
    <path d={data.map((d, i) => `${i ? "L" : "M"}${X(i).toFixed(1)} ${Y(d.y).toFixed(1)}`).join("")} className="ln" />{h != null && <><line x1={X(h)} x2={X(h)} y1={T} y2={H - B} className="cross" /><circle cx={X(h)} cy={Y(data[h].y)} r="5" className="dot" /></>}<circle cx={X(data.length - 1)} cy={Y(ys[ys.length - 1])} r="4" className="dot" /></svg><Tbl head={["Dia", "Valor"]} rows={data.map(d => [f(d.x), num(d.y)])} /></figure>;
}
const Tbl = ({ head, rows }: { head: string[]; rows: ReactNode[][] }) => <details className="tbl"><summary>Ver em tabela</summary><table><thead><tr>{head.map(h => <th key={h}>{h}</th>)}</tr></thead><tbody>{rows.map((r, i) => <tr key={i}>{r.map((c, j) => <td key={j}>{c}</td>)}</tr>)}</tbody></table></details>;
export function Bars({ data, names, fmt }: { data: { x: string; a: number; b: number }[]; names: [string, string]; fmt: (v: number) => string }) {
  const [h, sh] = useState<number | null>(null), [fr, W] = useW(), H = 190, B = 26, T = 10, mx = Math.max(1, ...data.flatMap(d => [d.a, d.b])), w = W / data.length, bw = Math.min(26, w / 3.2), y = (v: number) => (H - B - T) * v / mx;
  return <figure className="chart" ref={fr as any}><figcaption><span className="lgd"><i className="s1" />{names[0]}</span><span className="lgd"><i className="s2" />{names[1]}</span>{h != null && <b>{data[h].x}: {fmt(data[h].a)} e {fmt(data[h].b)}</b>}</figcaption><svg viewBox={`0 0 ${W} ${H}`} role="img" aria-label={`${names[0]} e ${names[1]} por mês`} onPointerLeave={() => sh(null)}><line x1={0} x2={W} y1={H - B} y2={H - B} className="grid" />
    {data.map((d, i) => { const c = w * i + w / 2; return <g key={d.x} onPointerEnter={() => sh(i)}><rect x={w * i} y={0} width={w} height={H} fill={h === i ? "rgba(140,200,255,.06)" : "transparent"} />{([[d.a, -bw - 1, "s1"], [d.b, 1, "s2"]] as const).map(([v, o, k]) => v > 0 && <path key={k} className={k} d={`M${c + o} ${H - B}v${-Math.max(0, y(v) - 4)}q0-4 4-4h${bw - 8}q4 0 4 4v${Math.max(0, y(v) - 4)}z`} />)}<text x={c} y={H - 8} textAnchor="middle">{W < 420 ? d.x.slice(0, 2) : d.x}</text></g>; })}</svg><Tbl head={["Mês", ...names]} rows={data.map(d => [d.x, fmt(d.a), fmt(d.b)])} /></figure>;
}
