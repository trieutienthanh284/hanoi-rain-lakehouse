// Ô tìm kiếm: phường/xã (ranh giới hiện hành), tên đường/phố (streets.json, OSM) và điểm ngập (flood_points.json).
// Hàm thuần, không phụ thuộc DOM/MapLibre (test/search.test.ts). So khớp không phân biệt dấu/hoa thường.

import { fold, type Ward } from './data';
import { isMapped, type FloodPoint, type FloodPointRecord } from './floodpoints';

/** Một tuyến trong streets.json (build_streets.py): tên, phường chứa điểm đại diện, điểm đại diện, bbox [W,S,E,N]. */
export interface Street {
  n: string;
  w: string;
  lat: number;
  lon: number;
  b: [number, number, number, number];
  k: number;
}

export interface StreetsDoc {
  schema: string;
  n: number;
  streets: Street[];
}

export type Place =
  | { kind: 'ward'; name: string; sub: string; lat: number; lon: number; ward: Ward }
  | { kind: 'street'; name: string; sub: string; lat: number; lon: number; bbox: [number, number, number, number] }
  | { kind: 'fp'; name: string; sub: string; lat: number; lon: number; id: string };

const STREET_PREFIX = /^(?:duong|pho|dai lo|tuyen duong|tuyen pho) /;
const WARD_PREFIX = /^(?:phuong|xa|thi tran) /;

/** 0 = khớp đầu tên (kể cả sau khi bỏ tiền tố), 1 = khớp đầu một từ, 2 = chứa ở giữa, -1 = không khớp. */
export function matchScore(key: string, q: string, prefix: RegExp): number {
  if (!q) return -1;
  const bare = key.replace(prefix, '');
  const qb = q.replace(prefix, '');
  if (key.startsWith(q) || bare.startsWith(qb)) return 0;
  if (key.includes(` ${q}`) || (qb !== q && bare.includes(` ${qb}`))) return 1;
  if (key.includes(q) || bare.includes(qb)) return 2;
  return -1;
}

export interface SearchIndex {
  wards: Ward[];
  streets: { s: Street; key: string }[];
  fps: { p: FloodPoint; key: string; ward: string }[];
}

export function buildIndex(wards: Ward[], streets: Street[], fps: FloodPointRecord[]): SearchIndex {
  return {
    wards,
    streets: streets.map((s) => ({ s, key: fold(s.n) })),
    fps: fps.filter(isMapped).map((p) => ({ p, key: fold(p.name), ward: fold(p.ward) })),
  };
}

export const SEARCH_LIMITS = { ward: 5, street: 6, fp: 5 } as const;

/** Kết quả theo nhóm (phường/xã, đường/phố, điểm ngập), mỗi nhóm sắp theo mức khớp rồi theo tên. */
export function searchPlaces(ix: SearchIndex, query: string): Place[] {
  const q = fold(query).replace(/[,.;]+/g, ' ').replace(/\s+/g, ' ').trim();
  if (!q) return [];
  const ranked = <T>(items: { v: T; score: number; tie: string }[], n: number) =>
    items
      .filter((x) => x.score >= 0)
      .sort((a, b) => a.score - b.score || a.tie.localeCompare(b.tie))
      .slice(0, n)
      .map((x) => x.v);

  const wards = ranked(
    ix.wards.map((w) => ({ v: w, score: matchScore(w.key, q, WARD_PREFIX), tie: w.key })),
    SEARCH_LIMITS.ward,
  ).map((w): Place => ({ kind: 'ward', name: w.name, sub: 'Phường/xã', lat: w.lat, lon: w.lon, ward: w }));

  const streets = ranked(
    ix.streets.map(({ s, key }) => ({ v: s, score: matchScore(key, q, STREET_PREFIX), tie: `${key}|${-s.k}` })),
    SEARCH_LIMITS.street,
  ).map((s): Place => ({ kind: 'street', name: s.n, sub: s.w || 'Đường/phố', lat: s.lat, lon: s.lon, bbox: s.b }));

  const fps = ranked(
    ix.fps.map(({ p, key, ward }) => {
      const a = matchScore(key, q, STREET_PREFIX);
      const b = ward ? matchScore(ward, q, WARD_PREFIX) : -1;
      // khớp tên điểm ưu tiên hơn khớp phường
      const score = a >= 0 ? a : b >= 0 ? 3 + b : -1;
      return { v: p, score, tie: p.id };
    }),
    SEARCH_LIMITS.fp,
  ).map((p): Place => ({ kind: 'fp', name: p.name, sub: p.ward || p.district_old || 'Điểm ngập', lat: p.lat, lon: p.lon, id: p.id }));

  return [...wards, ...streets, ...fps];
}
