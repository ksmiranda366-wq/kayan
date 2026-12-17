/** Planta da sede: medidas e posição real de cada funcionário. Usada pelo prédio e pelo interior. */
export const FH = 3.5, BASE = 5.2, HW = 15;                       // altura do andar, altura do térreo, meia largura
export type Spot = { x: number; z: number; ry: number; kind: "sala" | "mesa" };
export type Ag = { id: number; unidade: string; diretor: boolean; nome: string; estado: string };
export const floorY = (n: number) => BASE + (n - 1) * FH;

/** Contorno da laje: frente facetada com recuo para o elevador de vidro. z positivo é a frente. */
export const OUTLINE: [number, number][] = [[-15, -7.5], [15, -7.5], [15, 3.2], [10.5, 7], [3.4, 8], [2.9, 6.4], [-2.9, 6.4], [-3.4, 8], [-10.5, 7], [-15, 3.2]];
export const OFFICES: [number, number][] = [[-12.1, -4.7], [12.1, -4.7], [-7.4, -4.7], [7.4, -4.7]];       // salas individuais, 4,4 x 4,6 m
export const DESKS: Spot[] = [-1, 1].flatMap(s => [5.2, 2.7].flatMap((z, r) => (r === 0 ? [4.900, 7.100, 9.300] : [4.900, 7.100, 9.300, 11.500]).map(x => ({ x: s * x, z, ry: Math.PI, kind: "mesa" as const }))));
export const TABLE = { x: 0, z: -4.800 };
export const seatAt = (i: number) => { const a = [[-1.700, -.95, 0], [0, -.95, 0], [1.700, -.95, 0], [-.85, .95, Math.PI], [.85, .95, Math.PI]][i % 5]; return { x: TABLE.x + a[0], z: TABLE.z + a[1], ry: a[2] }; };

/** Diretores nas salas, equipe nas estações; cada área ocupa um lado do andar. */
export function placeFloor(units: { slug: string }[], agents: Ag[]): Map<number, Spot> {
  const out = new Map<number, Spot>(); let office = 0; const L = DESKS.slice(0, 7), R = DESKS.slice(7), free = [L, R];
  units.forEach((u, i) => {
    const side = free[i % 2], other = free[(i + 1) % 2];
    for (const a of agents.filter(x => x.unidade === u.slug)) {
      if (a.diretor && office < OFFICES.length) { const order = units.length > 1 ? [0, 1, 2, 3] : [0, 2, 1, 3], [x, z] = OFFICES[order[office++]]; out.set(a.id, { x, z: z - .55, ry: 0, kind: "sala" }); continue; }
      const s = side.shift() || other.shift(); if (s) out.set(a.id, s); else { const k = out.size; out.set(a.id, { x: -13 + (k % 9) * 3.2, z: .2, ry: 0, kind: "mesa" }); }
    }
  });
  return out;
}
