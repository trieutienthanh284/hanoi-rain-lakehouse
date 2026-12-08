import { readFileSync } from 'node:fs';
import { join } from 'node:path';
import { describe, expect, it } from 'vitest';
import {
  DayStore,
  FRAMES,
  SEASON_STEPS,
  buildWards,
  filterNews,
  fold,
  formatLocal,
  probCol,
  reasonKey,
  searchWards,
  seasonIndexOf,
  seasonTimeline,
  type GeoFeature,
  type Manifest,
  type NewsItem,
  type Pixel,
} from '../src/data';
import { circleWeights } from '../src/circle';
import { BANNER_NOTES } from '../src/text';

const DATA = join(__dirname, '..', 'public', 'data');
const read = (p: string) => JSON.parse(readFileSync(join(DATA, p), 'utf8'));
const store = () => new DayStore(async (p) => read(p), 6);

const manifest = read('manifest.json') as Manifest;
const pixels = (read('pixels.json') as { pixels: Pixel[] }).pixels;

describe('manifest / tệp phụ', () => {
  it('schema web-v1 và banner bắt buộc', () => {
    expect(manifest.schema).toBe('web-v1');
    expect(manifest.banner_required).toBe(true);
    expect(manifest.banner.vi.length).toBeGreaterThan(50);
    expect(manifest.contract.reason_codes).toEqual(['', 'himawari_outage', 'v1_city_only', 'no_source_row', 'no_source', 'no_data']);
    expect(manifest.contract.icon_codes).toEqual(['none', 'possible', 'high', 'no_data']);
    expect(BANNER_NOTES.map((n) => n.id)).toEqual(['a1', 'p4h_outage', 'october', 'missing_frames']);
  });
  it('137 pixel, 47 ô thành phố', () => {
    expect(pixels).toHaveLength(137);
    expect(pixels.filter((p) => p.is_city)).toHaveLength(47);
  });
  it('184 tệp ngày trong manifest', () => {
    const days = Object.keys(manifest.files as Record<string, unknown>).filter((k) => k.startsWith('days/'));
    expect(days).toHaveLength(184);
    expect(SEASON_STEPS).toBe(184 * 48);
    expect(seasonTimeline.locate(0).path).toBe('days/2025-05-01.json');
    expect(seasonTimeline.locate(SEASON_STEPS - 1).path).toBe('days/2025-10-31.json');
  });
});

describe('nạp tệp ngày', () => {
  it('30/09/2025: mốc, giá trị, lý do v1_city_only ở ô vành', async () => {
    const f = await store().get('days/2025-09-30.json');
    expect(f.times).toHaveLength(48);
    expect(f.n).toBe(137);
    const t = f.slotOf(Date.UTC(2025, 8, 30, 1, 0));
    expect(t).toBe(2);
    const ring = pixels.find((p) => !p.is_city)!;
    const city = pixels.find((p) => p.is_city)!;
    for (const L of FRAMES) {
      expect(f.value(probCol('v1', '2p5', L), t, ring.id)).toBeNull();
      expect(f.reason(reasonKey('v1', L), t, ring.id)).toBe('v1_city_only');
    }
    const v = f.value(probCol('v1', '2p5', 0), t, city.id);
    expect(v === null || (v >= 0 && v <= 100)).toBe(true);
  });
  it('null ↔ lý do ≠ "" cho mọi cột xác suất (1 ngày)', async () => {
    const f = await store().get('days/2025-10-15.json');
    for (const m of ['v1', 'p4h'] as const)
      for (const L of FRAMES)
        for (let t = 0; t < f.times.length; t++)
          for (const p of pixels) {
            const isNull = f.value(probCol(m, '2p5', L), t, p.id) === null;
            expect(isNull).toBe(f.reason(reasonKey(m, L), t, p.id) !== '');
          }
    expect(f.reason(reasonKey('p4h', 0), 10, pixels[0].id)).toBe('himawari_outage');
  });
  it('icon dùng mã icon_codes', async () => {
    const f = await store().get('days/2025-05-01.json');
    expect(f.icon('icon', 0, pixels[0].id)).toBe('no_data'); // A1
    const codes = new Set<string>();
    for (let t = 0; t < 48; t++) for (const p of pixels) codes.add(f.icon('icon_hindsight', t, p.id));
    for (const c of codes) expect(manifest.contract.icon_codes).toContain(c);
  });
  it('sự kiện Yagi nạp được', async () => {
    const f = await store().get('events/yagi.json');
    expect(f.times.length).toBe(144);
    expect(new Date(f.times[0]).toISOString()).toBe('2024-09-05T17:00:00.000Z');
  });
  it('bộ đệm LRU giữ tối đa 6 tệp', async () => {
    const s = store();
    for (const d of ['01', '02', '03', '04', '05', '06', '07']) await s.get(`days/2025-05-${d}.json`);
    expect(s.has('days/2025-05-01.json')).toBe(false);
    expect(s.has('days/2025-05-07.json')).toBe(true);
  });
});

describe('thời gian UTC+7', () => {
  it('mốc đầu mùa = 07:00 01/05/2025', () => {
    expect(formatLocal(seasonTimeline.timeAt(0))).toBe('07:00 01/05/2025 (UTC+7)');
    expect(seasonIndexOf(Date.UTC(2025, 4, 1, 0, 30))).toBe(1);
  });
});

describe('phường/xã', () => {
  const wards = buildWards((read('wards.geojson') as { features: GeoFeature[] }).features);
  it('126 phường/xã, tìm không dấu', () => {
    expect(wards).toHaveLength(126);
    expect(fold('Phường Đống Đa')).toBe('phuong dong da');
    expect(searchWards(wards, 'ba dinh')[0].name).toBe('Phường Ba Đình');
    expect(searchWards(wards, 'BACH MAI').map((w) => w.name)).toContain('Phường Bạch Mai');
  });
  it('điểm đại diện nằm trong Hà Nội', () => {
    for (const w of wards) {
      expect(w.lat).toBeGreaterThan(20.5);
      expect(w.lat).toBeLessThan(21.4);
      expect(w.lon).toBeGreaterThan(105.2);
      expect(w.lon).toBeLessThan(106.1);
    }
  });
});

describe('bản tin', () => {
  const items = (read('news.json') as { items: NewsItem[] }).items;
  it('lọc trong vòng r và ± 2 ngày', () => {
    const cells = new Set(circleWeights(21.005, 105.843, 2.5).map((w) => w.id));
    const hits = filterNews(items, cells, '2025-09-30', 2);
    expect(hits.length).toBeGreaterThan(0);
    for (const h of hits) {
      expect(h.rain_pixel_ids.some((id) => cells.has(id))).toBe(true);
      expect(h.event_date_start! <= '2025-10-02').toBe(true);
      expect((h.event_date_end ?? h.event_date_start)! >= '2025-09-28').toBe(true);
    }
    expect(filterNews(items, new Set([1]), '2025-09-30')).toHaveLength(0);
    expect(filterNews(items, cells, '2025-12-25')).toHaveLength(0);
  });
});
