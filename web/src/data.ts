// Nạp dữ liệu tĩnh web-v1 (web/public/data). Không xuất lại, không sửa: chỉ đọc.

export type Model = 'v1' | 'p4h';
export type Thr = '2p5' | '7p6';
export const FRAMES = [0, 30, 60] as const;
export type Frame = (typeof FRAMES)[number];

export interface Manifest {
  schema: string;
  banner: { vi: string; en: string };
  banner_required: boolean;
  attribution: Record<string, string>;
  web_text: { never: string[]; icons: string; probabilities: string };
  notes: string[];
  contract: { reason_codes: string[]; icon_codes: string[]; [k: string]: unknown };
  [k: string]: unknown;
}

export interface Pixel {
  id: number;
  lat: number;
  lon: number;
  is_city: boolean;
}

export interface DayFile {
  schema: string;
  date_utc?: string;
  event: string;
  t0_utc: string[];
  t0_local: string[];
  pixels: number[];
  rows: number;
  const: Record<string, string>;
  reason_codes: string[];
  icon_codes: string[];
  cols: Record<string, (number | null)[]>;
  reasons: Record<string, number[]>;
}

export interface EventDef {
  id: string;
  days_local: string[];
  label_product: string;
  file?: string;
  day_files?: string[];
  t0_utc_from?: string;
  t0_utc_to?: string;
}

export interface NewsItem {
  id: string;
  source_name: string;
  source_uri: string;
  event_type: string;
  feature_name?: string;
  location_text_verbatim?: string;
  temporal_text?: string;
  rain_period_text?: string;
  location_level: string;
  confidence: string;
  review_effective: string;
  event_date_start: string | null;
  event_date_end: string | null;
  rainfall_mm?: number | null;
  flood_depth_text?: string;
  flood_depth_m?: number | null;
  rain_pixel_ids: number[];
  historical: boolean;
}

export const SEASON_START_UTC = Date.UTC(2025, 4, 1, 0, 0); // 2025-05-01T00:00Z = 07:00 giờ VN
export const SEASON_DAYS = 184; // 2025-05-01 .. 2025-10-31 (ngày UTC)
export const STEP_MIN = 30;
export const SLOTS_PER_DAY = 48;
export const SEASON_STEPS = SEASON_DAYS * SLOTS_PER_DAY;

export function dataUrl(path: string): string {
  const base = (import.meta.env?.BASE_URL as string | undefined) ?? '/';
  return `${base}data/${path}`;
}

export type Fetcher = (path: string) => Promise<unknown>;

export const httpFetcher: Fetcher = async (path) => {
  const r = await fetch(dataUrl(path));
  if (!r.ok) throw new Error(`Không tải được ${path} (${r.status})`);
  return r.json();
};

export function utcDayString(ms: number): string {
  return new Date(ms).toISOString().slice(0, 10);
}

/** "2025-09-30T00:00Z" -> ms */
export function parseUtc(s: string): number {
  return Date.parse(s.length === 17 ? s.replace('Z', ':00Z') : s);
}

/** Bảng truy cập một tệp ngày / sự kiện: giá trị theo (mốc t, id ô). */
export class Frames {
  readonly n: number;
  readonly times: number[];
  private pix = new Map<number, number>();
  constructor(readonly f: DayFile) {
    this.n = f.pixels.length;
    f.pixels.forEach((id, i) => this.pix.set(id, i));
    this.times = f.t0_utc.map(parseUtc);
  }
  pixelIndex(id: number): number | undefined {
    return this.pix.get(id);
  }
  value(col: string, t: number, id: number): number | null {
    const p = this.pix.get(id);
    const arr = this.f.cols[col];
    if (p === undefined || !arr) return null;
    const v = arr[t * this.n + p];
    return v === undefined ? null : v;
  }
  /** Mã lý do (chuỗi) cho giá trị rỗng; '' = có giá trị. */
  reason(key: string, t: number, id: number): string {
    const p = this.pix.get(id);
    const arr = this.f.reasons[key];
    if (p === undefined || !arr) return 'no_data';
    return this.f.reason_codes[arr[t * this.n + p]] ?? 'no_data';
  }
  icon(col: 'icon' | 'icon_hindsight', t: number, id: number): string {
    const v = this.value(col, t, id);
    return v === null ? 'no_data' : (this.f.icon_codes[v] ?? 'no_data');
  }
  slotOf(ms: number): number {
    return this.times.indexOf(ms);
  }
}

export function probCol(model: Model, thr: Thr, frame: Frame): string {
  return `p_${model}_${thr}_F${frame}`;
}

export function reasonKey(model: Model, frame: Frame): string {
  return `${model}_F${frame}`;
}

/** Bộ nhớ đệm tệp ngày (LRU nhỏ) + nạp trước ngày kề. */
export class DayStore {
  private cache = new Map<string, Promise<Frames>>();
  constructor(
    private fetcher: Fetcher = httpFetcher,
    private max = 6,
  ) {}

  get(path: string): Promise<Frames> {
    let p = this.cache.get(path);
    if (p) {
      this.cache.delete(path);
      this.cache.set(path, p);
      return p;
    }
    p = this.fetcher(path).then((j) => new Frames(j as DayFile));
    p.catch(() => this.cache.delete(path));
    this.cache.set(path, p);
    while (this.cache.size > this.max) {
      const k = this.cache.keys().next().value as string;
      this.cache.delete(k);
    }
    return p;
  }

  has(path: string): boolean {
    return this.cache.has(path);
  }

  prefetch(paths: string[]): void {
    for (const p of paths) if (!this.cache.has(p)) this.get(p).catch(() => undefined);
  }
}

/** Dòng thời gian: mùa 2025 (bước 30 phút) hoặc sự kiện Yagi (một tệp). */
export interface Timeline {
  kind: 'season' | 'event';
  id: string;
  steps: number;
  timeAt(i: number): number;
  /** Tệp chứa mốc i và vị trí trong tệp. */
  locate(i: number): { path: string; ms: number };
  neighbours(i: number): string[];
}

export function dayPath(ms: number): string {
  return `days/${utcDayString(ms)}.json`;
}

export const seasonTimeline: Timeline = {
  kind: 'season',
  id: 'season',
  steps: SEASON_STEPS,
  timeAt: (i) => SEASON_START_UTC + i * STEP_MIN * 60000,
  locate(i) {
    const ms = SEASON_START_UTC + i * STEP_MIN * 60000;
    return { path: dayPath(ms), ms };
  },
  neighbours(i) {
    const ms = SEASON_START_UTC + i * STEP_MIN * 60000;
    const out: string[] = [];
    for (const d of [-1, 1]) {
      const m = ms + d * 86400000;
      if (m >= SEASON_START_UTC && m < SEASON_START_UTC + SEASON_DAYS * 86400000) out.push(dayPath(m));
    }
    return out;
  },
};

export function eventTimeline(id: string, path: string, times: number[]): Timeline {
  return {
    kind: 'event',
    id,
    steps: times.length,
    timeAt: (i) => times[i],
    locate: (i) => ({ path, ms: times[i] }),
    neighbours: () => [],
  };
}

export function seasonIndexOf(ms: number): number {
  return Math.round((ms - SEASON_START_UTC) / (STEP_MIN * 60000));
}

/** Giờ Việt Nam (UTC+7), không phụ thuộc múi giờ máy. */
export function localParts(ms: number): { date: string; time: string; dmy: string } {
  const d = new Date(ms + 7 * 3600000);
  const iso = d.toISOString();
  const date = iso.slice(0, 10);
  return { date, time: iso.slice(11, 16), dmy: `${date.slice(8, 10)}/${date.slice(5, 7)}/${date.slice(0, 4)}` };
}

export function formatLocal(ms: number): string {
  const p = localParts(ms);
  return `${p.time} ${p.dmy} (UTC+7)`;
}

/** Tin trong vòng r (theo ô mưa của tin) và ±days ngày quanh ngày địa phương. */
export function filterNews(
  items: NewsItem[],
  cells: Set<number>,
  localDate: string,
  days = 2,
): NewsItem[] {
  const c = Date.parse(`${localDate}T00:00:00Z`);
  const lo = c - days * 86400000;
  const hi = c + days * 86400000;
  return items.filter((it) => {
    if (!it.event_date_start) return false;
    if (!it.rain_pixel_ids.some((id) => cells.has(id))) return false;
    const s = Date.parse(`${it.event_date_start}T00:00:00Z`);
    const e = Date.parse(`${it.event_date_end ?? it.event_date_start}T00:00:00Z`);
    return s <= hi && e >= lo;
  });
}

/** Bỏ dấu tiếng Việt để tìm phường/xã. */
export function fold(s: string): string {
  return s
    .normalize('NFD')
    .replace(/[̀-ͯ]/g, '')
    .replace(/đ/g, 'd')
    .replace(/Đ/g, 'D')
    .toLowerCase()
    .replace(/\s+/g, ' ')
    .trim();
}

export interface Ward {
  name: string;
  kind: string;
  key: string;
  lat: number;
  lon: number;
  bbox: [number, number, number, number];
}

type Ring = number[][];

function ringCentroid(ring: Ring): [number, number, number] {
  let a = 0;
  let cx = 0;
  let cy = 0;
  for (let i = 0; i < ring.length - 1; i++) {
    const [x0, y0] = ring[i];
    const [x1, y1] = ring[i + 1];
    const f = x0 * y1 - x1 * y0;
    a += f;
    cx += (x0 + x1) * f;
    cy += (y0 + y1) * f;
  }
  if (a === 0) return [ring[0][0], ring[0][1], 0];
  return [cx / (3 * a), cy / (3 * a), Math.abs(a / 2)];
}

export function pointInRing(x: number, y: number, ring: Ring): boolean {
  let inside = false;
  for (let i = 0, j = ring.length - 1; i < ring.length; j = i++) {
    const [xi, yi] = ring[i];
    const [xj, yj] = ring[j];
    if (yi > y !== yj > y && x < ((xj - xi) * (y - yi)) / (yj - yi) + xi) inside = !inside;
  }
  return inside;
}

export interface GeoFeature {
  type: 'Feature';
  properties: Record<string, string>;
  geometry: { type: 'Polygon' | 'MultiPolygon'; coordinates: number[][][] | number[][][][] };
}

export function polygonsOf(g: GeoFeature['geometry']): number[][][][] {
  return g.type === 'Polygon' ? [g.coordinates as number[][][]] : (g.coordinates as number[][][][]);
}

export function buildWards(features: GeoFeature[]): Ward[] {
  return features
    .map((f) => {
      const polys = polygonsOf(f.geometry);
      let best: [number, number, number] = [0, 0, -1];
      let minx = Infinity;
      let miny = Infinity;
      let maxx = -Infinity;
      let maxy = -Infinity;
      for (const poly of polys) {
        const c = ringCentroid(poly[0]);
        if (c[2] > best[2]) best = c;
        for (const [x, y] of poly[0]) {
          minx = Math.min(minx, x);
          miny = Math.min(miny, y);
          maxx = Math.max(maxx, x);
          maxy = Math.max(maxy, y);
        }
      }
      let [lon, lat] = best;
      const main = polys.find((p) => ringCentroid(p[0])[2] === best[2]);
      if (main && !pointInRing(lon, lat, main[0])) {
        lon = (minx + maxx) / 2;
        lat = (miny + maxy) / 2;
      }
      const name = f.properties.name;
      return { name, kind: f.properties.kind, key: fold(name), lat, lon, bbox: [minx, miny, maxx, maxy] as Ward['bbox'] };
    })
    .sort((a, b) => a.name.localeCompare(b.name, 'vi'));
}

export function searchWards(wards: Ward[], q: string, limit = 8): Ward[] {
  const k = fold(q);
  if (!k) return [];
  const starts: Ward[] = [];
  const contains: Ward[] = [];
  for (const w of wards) {
    const bare = w.key.replace(/^(phuong|xa) /, '');
    if (bare.startsWith(k) || w.key.startsWith(k)) starts.push(w);
    else if (w.key.includes(k)) contains.push(w);
  }
  return [...starts, ...contains].slice(0, limit);
}
