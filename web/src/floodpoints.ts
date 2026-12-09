// Lớp "Điểm có nguy cơ úng ngập": dữ liệu điểm (flood_points.json) + luật tạm thời (flood_points_rules.json).
// Hàm thuần, không phụ thuộc DOM/MapLibre (test/floodpoints.test.ts). Mọi hằng số đọc từ JSON luật.

export type TriggerClass = '50-70' | '70-100' | '>100' | 'unknown';
export type PointLevel = 'possible' | 'high' | 'none';

/** Một điểm trong flood_points.json (điểm unresolved / unresolved_suspect có lat/lon/pixel_id = null, không vẽ). */
export interface FloodPointRecord {
  id: string;
  name: string;
  ward: string;
  district_old: string;
  kind: 'point' | 'segment' | 'underpass' | 'area';
  trigger_class: TriggerClass;
  trigger_verified: boolean;
  trigger_classes_seen: string[];
  trigger_source: string;
  pre_2025_season: boolean;
  pre_2025_verified: boolean;
  first_seen: string | null;
  last_seen: string | null;
  n_events: number;
  observed_dates: string[];
  sources: string[];
  n_sources: number;
  verified: boolean;
  source_specific: boolean;
  in_old_list: boolean;
  evidence?: string;
  lat: number | null;
  lon: number | null;
  pixel_id: number | null;
  geom_status: 'ok' | 'unresolved' | 'unresolved_suspect';
  geom_note: string | null;
}

/** Điểm đã có toạ độ trong 137 ô — dùng cho mọi phép tính cảnh báo. */
export type FloodPoint = FloodPointRecord & { lat: number; lon: number; pixel_id: number };

export function isMapped(p: FloodPointRecord): p is FloodPoint {
  return p.geom_status === 'ok' && p.lat !== null && p.lon !== null && p.pixel_id !== null;
}

export interface FloodPointsDoc {
  schema: string;
  generated_utc: string;
  n_points: number;
  n_resolved?: number;
  n_suspect?: number;
  points: FloodPointRecord[];
}

/** Các nguồn (URL) duy nhất kèm số điểm lấy từ mỗi nguồn, nhiều điểm trước. */
export function sourceCounts(points: FloodPointRecord[]): { url: string; n: number }[] {
  const m = new Map<string, number>();
  for (const p of points) for (const u of new Set(p.sources)) m.set(u, (m.get(u) ?? 0) + 1);
  return [...m].map(([url, n]) => ({ url, n })).sort((a, b) => b.n - a.n || a.url.localeCompare(b.url));
}

export interface ModeRules {
  label: string;
  a6h_col: string;
  a24h_col: string;
  threshold_scale: number;
  high_a6h_factor: number;
  high_a24h_mm: number;
  possible_prob_any: { col: string; min: number }[];
}

export interface FloodRules {
  schema: string;
  status: string;
  note: string;
  prob_data_scale: number;
  a6h_threshold_mm: Record<string, number>;
  operational: ModeRules;
  hindsight: ModeRules;
}

/** Lấy giá trị một cột tại ô của điểm ở mốc đang xét (null = không có giá trị). */
export type ColValue = (col: string) => number | null | undefined;

const EPS = 1e-9;
const ge = (v: number, thr: number) => v >= thr - EPS;

export function modeRules(rules: FloodRules, hindsight: boolean): ModeRules {
  return hindsight ? rules.hindsight : rules.operational;
}

/** Ngưỡng A6h (mm) của một lớp kích hoạt trong một chế độ (đã nhân threshold_scale). */
export function a6hThreshold(rules: FloodRules, trigger: string, hindsight: boolean): number {
  const base = rules.a6h_threshold_mm[trigger] ?? rules.a6h_threshold_mm.unknown;
  return base * modeRules(rules, hindsight).threshold_scale;
}

/**
 * Mức cảnh báo tại một điểm:
 * - null: thiếu giá trị cần để quyết định (A6h rỗng; hoặc đạt ngưỡng vàng nhưng mọi xác suất cần xét đều rỗng) -> không vẽ.
 * - 'high': A6h ≥ high_a6h_factor × T, hoặc A24h ≥ high_a24h_mm.
 * - 'possible': A6h ≥ T và (không có điều kiện xác suất, hoặc ít nhất một xác suất ≥ ngưỡng).
 * - 'none': còn lại.
 */
export function pointLevel(rules: FloodRules, trigger: string, hindsight: boolean, get: ColValue): PointLevel | null {
  const m = modeRules(rules, hindsight);
  const t = a6hThreshold(rules, trigger, hindsight);
  const a6h = get(m.a6h_col);
  if (a6h === null || a6h === undefined) return null;
  const a24h = get(m.a24h_col);
  if (ge(a6h, m.high_a6h_factor * t)) return 'high';
  if (a24h !== null && a24h !== undefined && ge(a24h, m.high_a24h_mm)) return 'high';
  if (!ge(a6h, t)) return 'none';
  if (!m.possible_prob_any.length) return 'possible';
  let seen = false;
  for (const { col, min } of m.possible_prob_any) {
    const v = get(col);
    if (v === null || v === undefined) continue;
    seen = true;
    if (ge(v, min * rules.prob_data_scale)) return 'possible';
  }
  return seen ? 'none' : null;
}

/** Bảng giá trị theo (cột, mốc, ô) — Frames trong data.ts thoả giao diện này. */
export interface ValueTable {
  value(col: string, t: number, id: number): number | null;
}

export function levelsAt(
  f: ValueTable,
  slot: number,
  points: FloodPoint[],
  rules: FloodRules,
  hindsight: boolean,
): Map<string, PointLevel | null> {
  const out = new Map<string, PointLevel | null>();
  for (const p of points) out.set(p.id, pointLevel(rules, p.trigger_class, hindsight, (c) => f.value(c, slot, p.pixel_id)));
  return out;
}

export function isAlert(l: PointLevel | null | undefined): l is 'possible' | 'high' {
  return l === 'possible' || l === 'high';
}

/** Các mốc (chỉ số trong tệp) có ít nhất một điểm cảnh báo. */
export function alertSlots(f: ValueTable, nSlots: number, points: FloodPoint[], rules: FloodRules, hindsight: boolean): boolean[] {
  const out: boolean[] = new Array(nSlots).fill(false);
  // gom theo ô: nhiều điểm cùng ô + cùng lớp kích hoạt cho cùng kết quả
  const keys = new Map<string, { trigger: string; pixel: number }>();
  for (const p of points) keys.set(`${p.pixel_id}|${p.trigger_class}`, { trigger: p.trigger_class, pixel: p.pixel_id });
  for (let t = 0; t < nSlots; t++) {
    for (const { trigger, pixel } of keys.values()) {
      if (isAlert(pointLevel(rules, trigger, hindsight, (c) => f.value(c, t, pixel)))) {
        out[t] = true;
        break;
      }
    }
  }
  return out;
}

export function haversineKm(lat1: number, lon1: number, lat2: number, lon2: number): number {
  const R = 6371.0088;
  const r = Math.PI / 180;
  const dLat = (lat2 - lat1) * r;
  const dLon = (lon2 - lon1) * r;
  const a = Math.sin(dLat / 2) ** 2 + Math.cos(lat1 * r) * Math.cos(lat2 * r) * Math.sin(dLon / 2) ** 2;
  return 2 * R * Math.asin(Math.min(1, Math.sqrt(a)));
}

export interface NearbySummary {
  possible: number;
  high: number;
  /** Điểm đang cảnh báo gần nhất (tối đa `limit`), kèm khoảng cách km. */
  nearest: { p: FloodPoint; level: 'possible' | 'high'; km: number }[];
}

export function nearbyAlerts(
  points: FloodPoint[],
  levels: Map<string, PointLevel | null>,
  lat: number,
  lon: number,
  rKm: number,
  limit = 5,
): NearbySummary {
  let possible = 0;
  let high = 0;
  const hits: NearbySummary['nearest'] = [];
  for (const p of points) {
    const level = levels.get(p.id);
    if (!isAlert(level)) continue;
    const km = haversineKm(lat, lon, p.lat, p.lon);
    if (km > rKm) continue;
    if (level === 'high') high++;
    else possible++;
    hits.push({ p, level, km });
  }
  hits.sort((a, b) => a.km - b.km);
  return { possible, high, nearest: hits.slice(0, limit) };
}

export const TRIGGER_TEXT: Record<string, string> = {
  '50-70': 'mưa 50–70 mm',
  '70-100': 'mưa 70–100 mm',
  '>100': 'mưa trên 100 mm',
  unknown: 'chưa rõ (dùng ngưỡng cao nhất)',
};

export const LEVEL_TEXT: Record<string, string> = {
  high: 'cảnh báo cao (đỏ)',
  possible: 'có thể (vàng)',
  none: 'không cảnh báo',
  null: 'không có dữ liệu',
};
