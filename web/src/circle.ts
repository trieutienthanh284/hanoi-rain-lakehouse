import { cellArea, cellToLatLng, polygonToCells, UNITS } from 'h3-js';
import { cellCenter, cellOf } from './grid';

const EARTH_R = 6371.0088;
export const H3_RES = 10; // lục giác ≈ 0,015 km², đủ mịn để chia diện tích vòng tròn r 1–5 km theo ô 0,1°

export interface CellWeight {
  id: number;
  /** Tỉ lệ diện tích vòng tròn nằm trong ô 0,1° này (tổng = 1). */
  frac: number;
}

export function destination(lat: number, lon: number, bearingDeg: number, km: number): [number, number] {
  const d = km / EARTH_R;
  const b = (bearingDeg * Math.PI) / 180;
  const p1 = (lat * Math.PI) / 180;
  const l1 = (lon * Math.PI) / 180;
  const p2 = Math.asin(Math.sin(p1) * Math.cos(d) + Math.cos(p1) * Math.sin(d) * Math.cos(b));
  const l2 = l1 + Math.atan2(Math.sin(b) * Math.sin(d) * Math.cos(p1), Math.cos(d) - Math.sin(p1) * Math.sin(p2));
  return [(p2 * 180) / Math.PI, (l2 * 180) / Math.PI];
}

/** Đa giác vòng tròn [lat, lon][] (vòng khép kín). */
export function circlePolygon(lat: number, lon: number, rKm: number, n = 96): [number, number][] {
  const ring: [number, number][] = [];
  for (let i = 0; i < n; i++) ring.push(destination(lat, lon, (360 * i) / n, rKm));
  ring.push(ring[0]);
  return ring;
}

/** Chia diện tích vòng tròn bán kính rKm theo các ô 0,1° gốc (dùng lục giác H3 phủ vòng tròn). */
export function circleWeights(lat: number, lon: number, rKm: number): CellWeight[] {
  const hexes = polygonToCells(circlePolygon(lat, lon, rKm), H3_RES);
  const acc = new Map<number, number>();
  let total = 0;
  for (const h of hexes) {
    const [hl, hn] = cellToLatLng(h);
    const a = cellArea(h, UNITS.km2);
    const id = cellOf(hl, hn);
    acc.set(id, (acc.get(id) ?? 0) + a);
    total += a;
  }
  if (total === 0) return [{ id: cellOf(lat, lon), frac: 1 }];
  return [...acc.entries()].map(([id, a]) => ({ id, frac: a / total })).sort((x, y) => y.frac - x.frac);
}

const DIRS = ['Bắc', 'Đông Bắc', 'Đông', 'Đông Nam', 'Nam', 'Tây Nam', 'Tây', 'Tây Bắc'];

export function bearing(lat1: number, lon1: number, lat2: number, lon2: number): number {
  const p1 = (lat1 * Math.PI) / 180;
  const p2 = (lat2 * Math.PI) / 180;
  const dl = ((lon2 - lon1) * Math.PI) / 180;
  const y = Math.sin(dl) * Math.cos(p2);
  const x = Math.cos(p1) * Math.sin(p2) - Math.sin(p1) * Math.cos(p2) * Math.cos(dl);
  return ((Math.atan2(y, x) * 180) / Math.PI + 360) % 360;
}

export function directionName(deg: number): string {
  return DIRS[Math.round(deg / 45) % 8];
}

export interface CircleStat {
  /** Trung bình theo diện tích trên phần có giá trị; null nếu cả vòng tròn không có giá trị. */
  mean: number | null;
  max: number | null;
  maxCell: number | null;
  /** Hướng từ tâm vòng tròn tới ô cao nhất ("tại chỗ" nếu tâm nằm trong ô đó). */
  maxDir: string | null;
  /** Tỉ lệ diện tích vòng tròn có giá trị (0..1). */
  coverage: number;
}

/**
 * Trung bình theo diện tích các ô gốc + ô cao nhất kèm hướng.
 * Cố ý KHÔNG gộp kiểu 1 − Π(1 − p): các ô không độc lập, gộp như vậy thổi phồng xác suất.
 */
export function circleStat(
  lat: number,
  lon: number,
  weights: CellWeight[],
  value: (id: number) => number | null | undefined,
): CircleStat {
  let s = 0;
  let w = 0;
  let max: number | null = null;
  let maxCell: number | null = null;
  for (const { id, frac } of weights) {
    const v = value(id);
    if (v === null || v === undefined) continue;
    s += v * frac;
    w += frac;
    if (max === null || v > max) {
      max = v;
      maxCell = id;
    }
  }
  let maxDir: string | null = null;
  if (maxCell !== null) {
    if (maxCell === cellOf(lat, lon)) maxDir = 'tại chỗ';
    else {
      const [cl, cn] = cellCenter(maxCell);
      maxDir = directionName(bearing(lat, lon, cl, cn));
    }
  }
  return { mean: w > 0 ? s / w : null, max, maxCell, maxDir, coverage: Math.min(1, w) };
}
