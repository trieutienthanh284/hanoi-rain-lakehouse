import { existsSync, readFileSync } from 'node:fs';
import { join } from 'node:path';
import { describe, expect, it } from 'vitest';
import { buildWards, type GeoFeature } from '../src/data';
import type { FloodPointsDoc } from '../src/floodpoints';
import { buildIndex, matchScore, searchPlaces, SEARCH_LIMITS, type Street, type StreetsDoc } from '../src/search';

const DATA = join(__dirname, '..', 'public', 'data');
const read = (p: string) => JSON.parse(readFileSync(join(DATA, p), 'utf8'));
const wards = buildWards((read('wards.geojson') as { features: GeoFeature[] }).features);
const fp = (read('flood_points.json') as FloodPointsDoc).points;

const st = (n: string, w: string, lat = 21, lon = 105.8, k = 1): Street => ({ n, w, lat, lon, b: [lon, lat, lon, lat], k });
const fakeStreets = [
  st('Đường Giải Phóng', 'Phường Bạch Mai', 20.99, 105.84, 12),
  st('Phố Triều Khúc', 'Phường Thanh Liệt', 20.985, 105.798, 4),
  st('Phố Bạch Mai', 'Phường Bạch Mai', 21.0, 105.85),
  st('Ngõ 1 Phố Giải Phóng', '', 20.99, 105.84),
];

describe('matchScore', () => {
  const P = /^(?:duong|pho) /;
  it('đầu tên, sau tiền tố, đầu từ, giữa từ', () => {
    expect(matchScore('duong giai phong', 'duong giai', P)).toBe(0);
    expect(matchScore('duong giai phong', 'giai phong', P)).toBe(0);
    expect(matchScore('pho giai phong', 'duong giai phong', P)).toBe(0); // gõ "đường" cho tên OSM "Phố"
    expect(matchScore('nga tu giai phong', 'giai phong', P)).toBe(1);
    expect(matchScore('duong giai phong', 'ai phong', P)).toBe(2);
    expect(matchScore('duong giai phong', 'kim lien', P)).toBe(-1);
  });
});

describe('searchPlaces', () => {
  const ix = buildIndex(wards, fakeStreets, fp);
  it('tên đường: "giai phong" / "Đường Giải Phóng" / "GIẢI PHÓNG" -> Đường Giải Phóng', () => {
    for (const q of ['giai phong', 'Đường Giải Phóng', 'GIẢI PHÓNG', 'duong giai phong']) {
      const r = searchPlaces(ix, q);
      const s = r.find((h) => h.kind === 'street');
      expect(s?.name, q).toBe('Đường Giải Phóng');
      expect(s?.sub).toBe('Phường Bạch Mai');
    }
  });
  it('"trieu khuc" -> phố Triều Khúc và điểm ngập HN_FP_057', () => {
    const r = searchPlaces(ix, 'trieu khuc');
    expect(r.some((h) => h.kind === 'street' && h.name === 'Phố Triều Khúc')).toBe(true);
    const f = r.find((h) => h.kind === 'fp');
    expect(f && f.kind === 'fp' ? f.id : null).toBe('HN_FP_057');
    expect(f!.lat).toBeCloseTo(20.98585, 4);
  });
  it('tìm điểm ngập theo phường (sau khi đã khớp tên)', () => {
    const p = fp.find((x) => x.ward && x.geom_status === 'ok')!;
    const r = searchPlaces(ix, p.ward);
    expect(r.filter((h) => h.kind === 'fp').length).toBeGreaterThan(0);
  });
  it('phường/xã vẫn tìm được, đứng trước; mỗi nhóm có giới hạn', () => {
    const r = searchPlaces(ix, 'bach mai');
    expect(r[0]).toMatchObject({ kind: 'ward', name: 'Phường Bạch Mai' });
    expect(r.some((h) => h.kind === 'street' && h.name === 'Phố Bạch Mai')).toBe(true);
    const many = searchPlaces(ix, 'a');
    expect(many.filter((h) => h.kind === 'ward').length).toBeLessThanOrEqual(SEARCH_LIMITS.ward);
    expect(many.filter((h) => h.kind === 'fp').length).toBeLessThanOrEqual(SEARCH_LIMITS.fp);
  });
  it('điểm chưa có toạ độ không xuất hiện; chuỗi rỗng -> []', () => {
    const r = searchPlaces(ix, 'Hầm chui số 5');
    expect(r.some((h) => h.kind === 'fp' && h.id === 'HN_FP_101')).toBe(false);
    expect(searchPlaces(ix, '  ')).toEqual([]);
  });
});

describe('streets.json (OSM)', () => {
  const path = join(DATA, 'streets.json');
  it.skipIf(!existsSync(path))('có Giải Phóng, Triều Khúc; kích thước hợp lý', () => {
    const doc = read('streets.json') as StreetsDoc;
    expect(doc.schema).toBe('streets-v1');
    expect(doc.n).toBe(doc.streets.length);
    expect(readFileSync(path).length).toBeLessThan(1_500_000);
    const ix = buildIndex(wards, doc.streets, fp);
    for (const q of ['giai phong', 'trieu khuc']) {
      const s = searchPlaces(ix, q).filter((h) => h.kind === 'street');
      expect(s.length, q).toBeGreaterThan(0);
    }
    for (const s of doc.streets) {
      expect(s.b[0] <= s.lon && s.lon <= s.b[2] && s.b[1] <= s.lat && s.lat <= s.b[3], s.n).toBe(true);
    }
  });
});
