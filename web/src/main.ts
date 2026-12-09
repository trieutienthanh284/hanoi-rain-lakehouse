import maplibregl, { type GeoJSONSource, type ImageSource, type MapMouseEvent } from 'maplibre-gl';
import 'maplibre-gl/dist/maplibre-gl.css';
import './style.css';
import { circlePolygon, circleStat, circleWeights, type CellWeight, type CircleStat } from './circle';
import { cellBounds } from './grid';
import { BINS, binOf, fieldSize, renderField, type FieldExtent } from './field';
import {
  DayStore,
  FRAMES,
  Frames as FramesTable,
  dayPath,
  SEASON_DAYS,
  SEASON_START_UTC,
  buildWards,
  eventTimeline,
  filterNews,
  formatLocal,
  httpFetcher,
  localParts,
  polygonsOf,
  probCol,
  reasonKey,
  seasonIndexOf,
  seasonTimeline,
  parseUtc,
  type EventDef,
  type Frame,
  type Frames,
  type GeoFeature,
  type Manifest,
  type Model,
  type NewsItem,
  type Pixel,
  type Thr,
  type Timeline,
  type Ward,
  type DayFile,
} from './data';
import {
  LEVEL_TEXT,
  TRIGGER_TEXT,
  STEP_MS,
  alertSlots,
  extendHeld,
  heldLevelsAt,
  holdSteps,
  isAlert,
  isMapped,
  sourceCounts,
  nearbyAlerts,
  timeLookback,
  type FloodPoint,
  type FloodPointRecord,
  type FloodPointsDoc,
  type FloodRules,
  type PointLevel,
} from './floodpoints';
import { buildIndex, searchPlaces, type Place, type SearchIndex, type Street, type StreetsDoc } from './search';
import * as T from './text';

const STYLE_URL = 'https://tiles.openfreemap.org/styles/positron';
const $ = <E extends HTMLElement = HTMLElement>(id: string) => document.getElementById(id) as E;
const esc = (s: unknown) =>
  String(s ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[c]!);
const pct = (v: number | null) => (v === null ? '—' : `${Math.round(v)} %`);
const mm = (v: number | null, d = 0) => (v === null ? '—' : `${v.toFixed(d).replace('.', ',')} mm`);

type Tab = 'area' | 'news' | 'sources';

interface Sel {
  lat: number;
  lon: number;
  name: string;
}

const state = {
  timeline: seasonTimeline as Timeline,
  i: seasonIndexOf(Date.UTC(2025, 8, 30, 1, 0)), // 30/09/2025 08:00 giờ VN
  frame: 0 as Frame,
  model: 'v1' as Model,
  thr: '2p5' as Thr,
  compare: false,
  r: 2.5,
  sel: { lat: 21.0285, lon: 105.8542, name: 'Hồ Hoàn Kiếm' } as Sel | null,
  tab: 'area' as Tab,
  playing: false,
  bannerOpen: false,
  explainOpen: false,
  fp: true,
};

let manifest: Manifest;
let pixels: Pixel[] = [];
let events: EventDef[] = [];
let news: NewsItem[] = [];
let wards: Ward[] = [];
let extent: FieldExtent;
let weights: CellWeight[] = [];
const store = new DayStore(httpFetcher, 6);
let map: maplibregl.Map;
let mapReady = false;
let renderSeq = 0;
let playTimer: number | undefined;
let pendingT: number | null = null;
let fpPoints: FloodPoint[] = []; // điểm có toạ độ (vẽ được)
let fpAll: FloodPointRecord[] = []; // mọi điểm, kể cả unresolved (tab Nguồn dữ liệu)
let fpRules: FloodRules | null = null;
let fpLevels = new Map<string, PointLevel | null>();
let fpHeld = new Set<string>(); // điểm đang giữ icon (mưa đã giảm)
let fpPopup: maplibregl.Popup | undefined;
let fpPopupId: string | null = null;

// ---------- khởi động ----------

async function boot() {
  readHash();
  try {
    const [m, px, ev, nw, wd, bd] = await Promise.all([
      httpFetcher('manifest.json'),
      httpFetcher('pixels.json'),
      httpFetcher('events.json'),
      httpFetcher('news.json'),
      httpFetcher('wards.geojson'),
      httpFetcher('boundary.geojson'),
    ]);
    manifest = m as Manifest;
    pixels = (px as { pixels: Pixel[] }).pixels;
    events = (ev as { events: EventDef[] }).events;
    news = (nw as { items: NewsItem[] }).items;
    const wardFc = wd as { features: GeoFeature[] };
    wards = buildWards(wardFc.features);
    const boundary = bd as { features: GeoFeature[] };
    const lats = pixels.map((p) => p.lat);
    const lons = pixels.map((p) => p.lon);
    extent = {
      west: Math.min(...lons) - 0.05,
      east: Math.max(...lons) + 0.05,
      south: Math.min(...lats) - 0.05,
      north: Math.max(...lats) + 0.05,
      step: 0.004,
    };
    await loadFloodPoints();
    renderBanner();
    renderStatic();
    if (state.timeline.id !== 'season') await enterEvent(state.timeline.id, false);
    await initMap(boundary.features, wardFc);
    updateWeights();
    await update();
  } catch (e) {
    showStatus(`Lỗi tải dữ liệu: ${(e as Error).message}`);
    throw e;
  }
}

async function loadFloodPoints() {
  try {
    const [d, r] = await Promise.all([httpFetcher('flood_points.json'), httpFetcher('flood_points_rules.json')]);
    fpAll = (d as FloodPointsDoc).points;
    fpPoints = fpAll.filter(isMapped);
    fpRules = r as FloodRules;
  } catch (e) {
    console.warn('Không tải được lớp điểm úng ngập:', (e as Error).message);
    fpPoints = [];
    fpAll = [];
    fpRules = null;
  }
}

const fpOn = () => state.fp && fpRules !== null && fpPoints.length > 0;

let statusTimer: number | undefined;
function flashStatus(msg: string) {
  showStatus(msg);
  window.clearTimeout(statusTimer);
  statusTimer = window.setTimeout(() => showStatus(null), 2500);
}

function showStatus(msg: string | null) {
  const el = $('status');
  el.hidden = !msg;
  el.textContent = msg ?? '';
}

// ---------- bản đồ ----------

function drawIcon(kind: 'possible' | 'high' | 'imerg'): ImageData {
  const s = 44;
  const c = document.createElement('canvas');
  c.width = c.height = s;
  const g = c.getContext('2d')!;
  if (kind === 'imerg') {
    g.translate(s / 2, s / 2);
    g.rotate(Math.PI / 4);
    g.fillStyle = '#ffffff';
    g.strokeStyle = '#7c3aed';
    g.lineWidth = 4;
    g.fillRect(-13, -13, 26, 26);
    g.strokeRect(-13, -13, 26, 26);
    g.setTransform(1, 0, 0, 1, 0, 0);
    g.fillStyle = '#7c3aed';
  } else {
    g.beginPath();
    g.arc(s / 2, s / 2, 18, 0, Math.PI * 2);
    g.fillStyle = kind === 'high' ? '#c2410c' : '#f59e0b';
    g.fill();
    g.lineWidth = 3;
    g.strokeStyle = '#ffffff';
    g.stroke();
    g.fillStyle = '#ffffff';
  }
  g.font = 'bold 26px system-ui, sans-serif';
  g.textAlign = 'center';
  g.textBaseline = 'middle';
  g.fillText('!', s / 2, s / 2 + 1);
  return g.getImageData(0, 0, s, s);
}

/** Icon điểm úng ngập: giọt nước có "!" (nhỏ hơn icon ô) hoặc chấm xám cho điểm không cảnh báo. */
function drawFpIcon(kind: 'possible' | 'high' | 'dot'): ImageData {
  const s = kind === 'dot' ? 20 : 34;
  const c = document.createElement('canvas');
  c.width = c.height = s;
  const g = c.getContext('2d')!;
  if (kind === 'dot') {
    g.beginPath();
    g.arc(s / 2, s / 2, 6.5, 0, Math.PI * 2);
    g.fillStyle = '#475569';
    g.fill();
    g.lineWidth = 2.5;
    g.strokeStyle = '#ffffff';
    g.stroke();
    return g.getImageData(0, 0, s, s);
  }
  // giọt nước (đầu nhọn hướng lên), cùng hình với logo trang
  g.translate(1, 1);
  g.scale((s - 2) / 16, (s - 2) / 16);
  const drop = new Path2D('M8 1C5 6 3 8.5 3 10.5a5 5 0 0 0 10 0C13 8.5 11 6 8 1z');
  g.fillStyle = kind === 'high' ? '#dc2626' : '#eab308';
  g.fill(drop);
  g.lineWidth = 1.3;
  g.strokeStyle = '#ffffff';
  g.stroke(drop);
  g.setTransform(1, 0, 0, 1, 0, 0);
  g.fillStyle = kind === 'high' ? '#ffffff' : '#422006';
  g.font = `bold ${Math.round(s * 0.42)}px system-ui, sans-serif`;
  g.textAlign = 'center';
  g.textBaseline = 'middle';
  g.fillText('!', s / 2, s * 0.64);
  return g.getImageData(0, 0, s, s);
}

const FALLBACK_STYLE: maplibregl.StyleSpecification = {
  version: 8,
  sources: {},
  layers: [{ id: 'bg', type: 'background', paint: { 'background-color': '#f1f5f9' } }],
};

/** Làm dịu nền positron: ẩn số hiệu đường / POI / nhà, nhãn còn lại nhạt hơn để không đè lớp mưa. */
const HIDE_SYMBOL = /shield|ref|poi|housenumber|aerodrome|airport|rail|transit|oneway|building|water_name_line/i;
function quietStyle(style: maplibregl.StyleSpecification): maplibregl.StyleSpecification {
  for (const l of style.layers) {
    if (l.type !== 'symbol') continue;
    const tf = JSON.stringify(l.layout?.['text-field'] ?? '');
    if (HIDE_SYMBOL.test(l.id) || /"ref"|\{ref\}/.test(tf)) {
      l.layout = { ...l.layout, visibility: 'none' };
      continue;
    }
    const minor = /road|highway|street|path|transportation/i.test(l.id);
    l.paint = { ...l.paint, 'text-opacity': minor ? 0.45 : 0.72, 'icon-opacity': 0.5 };
    if (minor) l.minzoom = Math.max(l.minzoom ?? 0, 12);
  }
  return style;
}

/** Style OpenFreeMap positron; nếu không tải được thì nền trơn để lớp mưa vẫn hiện. */
async function loadStyle(): Promise<string | maplibregl.StyleSpecification> {
  try {
    const ctl = new AbortController();
    const to = setTimeout(() => ctl.abort(), 8000);
    const r = await fetch(STYLE_URL, { signal: ctl.signal });
    clearTimeout(to);
    if (!r.ok) throw new Error(String(r.status));
    return quietStyle((await r.json()) as maplibregl.StyleSpecification);
  } catch {
    console.info('Không tải được bản đồ nền OpenFreeMap; dùng nền trơn.');
    return FALLBACK_STYLE;
  }
}

async function initMap(boundary: GeoFeature[], wardFc: { features: GeoFeature[] }) {
  map = new maplibregl.Map({
    container: 'map',
    style: await loadStyle(),
    center: [105.85, 21.03],
    zoom: window.innerWidth < 760 ? 8.4 : 9.3,
    minZoom: 7,
    maxZoom: 15,
    attributionControl: false,
  });
  map.addControl(new maplibregl.NavigationControl({ showCompass: false }), 'top-right');
  // ghi nguồn đặt góc trên phải (dưới nút zoom) để không bị dock thời gian che
  map.addControl(new maplibregl.AttributionControl({ compact: true, customAttribution: T.BASEMAP_ATTRIBUTION }), 'top-right');
  map.on('error', (e) => console.warn('map:', e.error?.message ?? e));
  map.on('load', () => {
    for (const k of ['possible', 'high', 'imerg'] as const) map.addImage(`icon-${k}`, drawIcon(k), { pixelRatio: 2 });
    const world = [
      [-180, -85],
      [180, -85],
      [180, 85],
      [-180, 85],
      [-180, -85],
    ];
    const holes = boundary.flatMap((f) => polygonsOf(f.geometry).map((p) => p[0]));
    const firstSymbol = map.getStyle().layers.find((l) => l.type === 'symbol')?.id;
    const c = fieldCoords();
    map.addSource('field', { type: 'image', url: blankPng(), coordinates: c });
    map.addLayer(
      { id: 'field', type: 'raster', source: 'field', paint: { 'raster-opacity': 0.5, 'raster-fade-duration': 0, 'raster-resampling': 'linear' } },
      firstSymbol,
    );
    map.addSource('mask', {
      type: 'geojson',
      data: { type: 'Feature', properties: {}, geometry: { type: 'Polygon', coordinates: [world, ...holes] } },
    });
    map.addLayer({ id: 'mask', type: 'fill', source: 'mask', paint: { 'fill-color': '#e2e8f0', 'fill-opacity': 0.55 } }, firstSymbol);
    map.addSource('wards', { type: 'geojson', data: wardFc as unknown as GeoJSON.FeatureCollection });
    map.addLayer({
      id: 'wards-line',
      type: 'line',
      source: 'wards',
      minzoom: 10.5,
      paint: { 'line-color': '#94a3b8', 'line-width': 0.5, 'line-opacity': 0.45 },
    });
    map.addSource('boundary', { type: 'geojson', data: { type: 'FeatureCollection', features: boundary } as unknown as GeoJSON.FeatureCollection });
    map.addLayer({ id: 'boundary', type: 'line', source: 'boundary', paint: { 'line-color': '#1e3a8a', 'line-width': 1.4, 'line-opacity': 0.7 } });
    map.addSource('circle', { type: 'geojson', data: emptyFc() });
    map.addLayer({ id: 'circle-fill', type: 'fill', source: 'circle', paint: { 'fill-color': '#1e3a8a', 'fill-opacity': 0.06 } });
    map.addLayer({
      id: 'circle-line',
      type: 'line',
      source: 'circle',
      paint: { 'line-color': '#1e3a8a', 'line-width': 2, 'line-dasharray': [3, 2] },
    });
    map.addSource('maxcell', { type: 'geojson', data: emptyFc() });
    map.addLayer({ id: 'maxcell', type: 'line', source: 'maxcell', paint: { 'line-color': '#94a3b8', 'line-width': 1.5, 'line-opacity': 0.4, 'line-dasharray': [2, 2] } });
    map.addSource('icons', { type: 'geojson', data: emptyFc() });
    map.addLayer({
      id: 'icons-gc',
      type: 'symbol',
      source: 'icons',
      filter: ['==', ['get', 'kind'], 'gc'],
      layout: {
        'icon-image': ['concat', 'icon-', ['get', 'level']],
        'icon-allow-overlap': true,
        'icon-size': ['interpolate', ['linear'], ['zoom'], 8, 0.7, 12, 1],
        'icon-offset': ['case', ['boolean', ['get', 'shift'], false], ['literal', [-10, 0]], ['literal', [0, 0]]],
      },
    });
    map.addLayer({
      id: 'icons-imerg',
      type: 'symbol',
      source: 'icons',
      filter: ['==', ['get', 'kind'], 'imerg'],
      layout: {
        'icon-image': 'icon-imerg',
        'icon-allow-overlap': true,
        'icon-size': ['interpolate', ['linear'], ['zoom'], 8, 0.7, 12, 1],
        'icon-offset': ['literal', [10, 0]],
      },
    });
    addFloodPointsLayer();
    map.addSource('center', { type: 'geojson', data: emptyFc() });
    map.addLayer({
      id: 'center',
      type: 'circle',
      source: 'center',
      paint: { 'circle-radius': 5, 'circle-color': '#1e3a8a', 'circle-stroke-color': '#fff', 'circle-stroke-width': 2 },
    });
    mapReady = true;
    // ghi nguồn gọn (nút ⓘ) ngay từ đầu, bấm để mở
    document.querySelector('.maplibregl-ctrl-attrib')?.classList.remove('maplibregl-compact-show');
    if (state.sel) map.jumpTo({ center: [state.sel.lon, state.sel.lat] });
    update();
  });
  map.on('click', 'flood-points', (e) => {
    const id = e.features?.[0]?.properties?.id as string | undefined;
    if (id) openFpPopup(id);
  });
  map.on('mouseenter', 'flood-points', () => (map.getCanvas().style.cursor = 'pointer'));
  map.on('mouseleave', 'flood-points', () => (map.getCanvas().style.cursor = ''));
  map.on('click', (e: MapMouseEvent) => {
    if (map.getLayer('flood-points') && map.queryRenderedFeatures(e.point, { layers: ['flood-points'] }).length) return;
    select({ lat: e.lngLat.lat, lon: e.lngLat.lng, name: `${e.lngLat.lat.toFixed(3)} N, ${e.lngLat.lng.toFixed(3)} E` }, false);
  });
}

function emptyFc(): GeoJSON.FeatureCollection {
  return { type: 'FeatureCollection', features: [] };
}

function fieldCoords(): [[number, number], [number, number], [number, number], [number, number]] {
  const { west: w, east: e, north: n, south: s } = extent;
  return [
    [w, n],
    [e, n],
    [e, s],
    [w, s],
  ];
}

let blank: string | undefined;
function blankPng(): string {
  if (!blank) {
    const c = document.createElement('canvas');
    c.width = c.height = 1;
    blank = c.toDataURL();
  }
  return blank;
}

const fieldCanvas = document.createElement('canvas');

function drawField(f: Frames | null, slot: number) {
  if (!mapReady) return;
  const { w, h } = fieldSize(extent);
  fieldCanvas.width = w;
  fieldCanvas.height = h;
  const g = fieldCanvas.getContext('2d')!;
  if (f && slot >= 0) {
    const col = probCol(state.model, state.thr, state.frame);
    const img = renderField(extent, (id) => f.value(col, slot, id));
    g.putImageData(new ImageData(img as unknown as Uint8ClampedArray<ArrayBuffer>, w, h), 0, 0);
  } else g.clearRect(0, 0, w, h);
  (map.getSource('field') as ImageSource).updateImage({ url: fieldCanvas.toDataURL(), coordinates: fieldCoords() });
}

function drawIcons(f: Frames | null, slot: number) {
  if (!mapReady) return;
  const feats: GeoJSON.Feature[] = [];
  if (f && slot >= 0) {
    for (const p of pixels) {
      const gc = f.icon('icon', slot, p.id);
      const im = state.compare ? f.icon('icon_hindsight', slot, p.id) : 'none';
      const imOn = im === 'possible' || im === 'high';
      if (gc === 'possible' || gc === 'high')
        feats.push({ type: 'Feature', properties: { kind: 'gc', level: gc, shift: imOn }, geometry: { type: 'Point', coordinates: [p.lon, p.lat] } });
      if (imOn)
        feats.push({ type: 'Feature', properties: { kind: 'imerg', level: im }, geometry: { type: 'Point', coordinates: [p.lon, p.lat] } });
    }
  }
  (map.getSource('icons') as GeoJSONSource).setData({ type: 'FeatureCollection', features: feats });
}

// ---------- điểm có nguy cơ úng ngập ----------

const FP_RANK: Record<string, number> = { high: 0, possible: 1 };

function addFloodPointsLayer() {
  for (const k of ['possible', 'high', 'dot'] as const) map.addImage(`fp-${k}`, drawFpIcon(k), { pixelRatio: 2 });
  map.addSource('flood-points', { type: 'geojson', data: emptyFc() });
  const style = map.getStyle();
  // nhãn tên chỉ khi bản đồ nền có glyphs; dùng font của lớp chữ sẵn có
  const font = style.layers.map((l) => (l.type === 'symbol' ? l.layout?.['text-font'] : undefined)).find((f) => Array.isArray(f)) as
    | string[]
    | undefined;
  const alertImg: maplibregl.ExpressionSpecification = ['match', ['get', 'level'], 'high', 'fp-high', 'possible', 'fp-possible', ''];
  const allImg: maplibregl.ExpressionSpecification = ['match', ['get', 'level'], 'high', 'fp-high', 'possible', 'fp-possible', 'fp-dot'];
  const layout: maplibregl.SymbolLayerSpecification['layout'] = {
    'icon-image': ['step', ['zoom'], alertImg, 12, allImg],
    'icon-allow-overlap': false,
    'icon-padding': 1,
    'icon-size': ['interpolate', ['linear'], ['zoom'], 8, 0.8, 13, 1.1],
    'symbol-sort-key': ['get', 'rank'],
    visibility: state.fp ? 'visible' : 'none',
  };
  if (style.glyphs && font) {
    Object.assign(layout, {
      'text-field': ['step', ['zoom'], '', 13, ['get', 'name']],
      'text-font': font,
      'text-size': 11,
      'text-offset': [0, 0.9],
      'text-anchor': 'top',
      'text-optional': true,
      'text-allow-overlap': false,
      'text-max-width': 9,
    });
  }
  map.addLayer({
    id: 'flood-points',
    type: 'symbol',
    source: 'flood-points',
    layout,
    paint: {
      'icon-opacity': ['case', ['<', ['get', 'rank'], 2], 1, 0.6],
      'text-color': '#334155',
      'text-halo-color': '#ffffff',
      'text-halo-width': 1.2,
    },
  });
}

/** `earlier`: tệp chứa mốc hold_steps trước (ngày hôm trước khi gần 00:00), để giữ icon qua ranh giới ngày. */
function drawFloodPoints(f: Frames | null, slot: number, earlier: Frames | null = null) {
  if (f && slot >= 0 && fpRules) {
    const r = heldLevelsAt(timeLookback(f.times[slot], [f, earlier]), fpPoints, fpRules, state.compare);
    fpLevels = r.levels;
    fpHeld = r.held;
  } else {
    fpLevels = new Map();
    fpHeld = new Set();
  }
  if (f && fpRules) recordAlerts(state.timeline.locate(state.i).path, f);
  if (!mapReady || !map.getSource('flood-points')) return;
  map.setLayoutProperty('flood-points', 'visibility', fpOn() ? 'visible' : 'none');
  const feats: GeoJSON.Feature[] = [];
  for (const p of fpPoints) {
    const level = fpLevels.get(p.id);
    if (level === null || level === undefined) continue; // không có dữ liệu -> không vẽ
    const props = { id: p.id, name: p.name, level, held: fpHeld.has(p.id), rank: isAlert(level) ? FP_RANK[level] : 2 };
    feats.push({ type: 'Feature', properties: props, geometry: { type: 'Point', coordinates: [p.lon, p.lat] } });
  }
  (map.getSource('flood-points') as GeoJSONSource).setData({ type: 'FeatureCollection', features: feats });
  if (fpPopupId) fpPopup?.setHTML(fpPopupHtml(fpPopupId));
}

const dmy = (d: string | null) => (d ? `${d.slice(8, 10)}/${d.slice(5, 7)}/${d.slice(0, 4)}` : '—');
const hostOf = (u: string) => {
  try {
    return new URL(u).hostname.replace(/^www\./, '');
  } catch {
    return u;
  }
};
/** Đoạn cuối đường dẫn (bỏ đuôi, gạch nối -> khoảng trắng), để phân biệt các bài cùng một trang. */
const slugOf = (u: string) => {
  try {
    const seg = new URL(u).pathname.split('/').filter(Boolean).pop() ?? '';
    const t = decodeURIComponent(seg).replace(/\.[a-z]+$/i, '').replace(/[-_]+/g, ' ').trim();
    return t.length > 60 ? `${t.slice(0, 57)}…` : t;
  } catch {
    return '';
  }
};
const safeUrl = (u: string) => /^https?:\/\//i.test(u);

const FP_MAX_LINKS = 3;

function fpPopupHtml(id: string): string {
  const p = fpPoints.find((x) => x.id === id);
  if (!p) return '';
  const level = fpLevels.get(p.id) ?? null;
  const mode = state.compare ? fpRules!.hindsight.label : fpRules!.operational.label;
  const place = [p.ward, p.district_old ? `quận cũ ${p.district_old}` : ''].filter(Boolean).join(' · ') || 'Phường/xã: chưa rõ';
  const trig = `${TRIGGER_TEXT[p.trigger_class] ?? p.trigger_class}${p.trigger_verified ? '' : ' (chưa kiểm)'}`;
  const dates = p.observed_dates.length ? ` (${p.observed_dates.map(dmy).join(', ')})` : '';
  const links = p.source_specific
    ? p.sources
        .filter(safeUrl)
        .slice(0, FP_MAX_LINKS)
        .map((u) => `<a href="${esc(u)}" target="_blank" rel="noopener noreferrer">${esc(hostOf(u))}</a>`)
        .join(', ')
    : '';
  return `<div class="fp-pop">
      <b class="fp-name">${esc(p.name)}</b>
      <div class="fp-sub">${esc(place)} · ${esc(T.FP_KIND_TEXT[p.kind] ?? p.kind)}</div>
      <div class="fp-lvl ${esc(level ?? 'nodata')}">Mức hiện tại · ${esc(mode)}: <b>${esc(LEVEL_TEXT[String(level)])}</b>${
        fpHeld.has(p.id) ? ` <span class="fp-held">${esc(T.FP_HELD)}</span>` : ''
      }</div>
      <dl>
        <dt>Cấp mưa kích hoạt</dt><dd>${esc(trig)}</dd>
        <dt>Số lần đã ghi nhận</dt><dd>${p.n_events}${esc(dates)}</dd>
      </dl>
      ${links ? `<div class="fp-src">Nguồn: ${links}${p.sources.length > FP_MAX_LINKS ? ` <span class="muted">+${p.sources.length - FP_MAX_LINKS}</span>` : ''}</div>` : ''}
      ${p.verified ? '' : `<div class="fp-unv">${esc(T.FP_UNVERIFIED)}</div>`}
      ${p.geom_note && p.geom_note !== 'manual' && p.geom_note !== 'intersection' ? `<div class="fp-unv">${esc(T.FP_GEOM_NOTE[p.geom_note] ?? '')}</div>` : ''}
      <div class="fp-note">${esc(T.FP_NOTE)}</div>
    </div>`;
}

function openFpPopup(id: string) {
  const p = fpPoints.find((x) => x.id === id);
  if (!p) return;
  fpPopup?.remove();
  fpPopupId = id;
  fpPopup = new maplibregl.Popup({ closeButton: true, maxWidth: '290px', className: 'fp-popup', offset: 10 })
    .setLngLat([p.lon, p.lat])
    .setHTML(fpPopupHtml(id))
    .addTo(map);
  fpPopup.on('close', () => {
    if (fpPopupId === id) fpPopupId = null;
  });
}

// --- các mốc có ≥ 1 điểm cảnh báo (thanh thời gian) ---

/** Theo tệp (ngày/sự kiện): mốc nào có ít nhất một điểm cảnh báo, cho cả hai chế độ. */
const alertCache = new Map<string, { times: number[]; op: boolean[]; hs: boolean[] }>();

function recordAlerts(path: string, f: Frames) {
  if (alertCache.has(path) || !fpRules) return;
  const n = f.times.length;
  alertCache.set(path, {
    times: f.times,
    op: alertSlots(f, n, fpPoints, fpRules, false),
    hs: alertSlots(f, n, fpPoints, fpRules, true),
  });
  scheduleMarks();
}

/** Chỉ số trên dòng thời gian hiện tại của các mốc có cảnh báo (theo chế độ đang xem). */
function alertIndices(): number[] {
  const tl = state.timeline;
  const out: number[] = [];
  const pick = (e: { op: boolean[]; hs: boolean[] }) => (state.compare ? e.hs : e.op);
  const hold = fpRules ? holdSteps(fpRules, state.compare) : 0;
  if (tl.kind === 'event') {
    const e = alertCache.get(tl.locate(0).path);
    if (e) pick(e).forEach((a, k) => a && out.push(k));
    return extendHeld(out, hold, tl.steps);
  }
  for (const [path, e] of alertCache) {
    if (!path.startsWith('days/')) continue;
    pick(e).forEach((a, k) => {
      if (!a) return;
      const i = seasonIndexOf(e.times[k]);
      if (i >= 0 && i < tl.steps) out.push(i);
    });
  }
  return extendHeld(out, hold, tl.steps);
}

let marksQueued = false;
function scheduleMarks() {
  if (marksQueued) return;
  marksQueued = true;
  requestAnimationFrame(() => {
    marksQueued = false;
    renderMarks();
  });
}

function renderMarks() {
  const el = document.getElementById('ck-marks');
  if (!el) return;
  const nb = document.getElementById('ck-nextalert');
  if (nb) nb.hidden = !fpOn();
  if (!fpOn()) {
    el.innerHTML = '';
    return;
  }
  const tl = state.timeline;
  const max = Math.max(1, tl.steps - 1);
  const idx = alertIndices();
  const runs: [number, number][] = [];
  for (const i of idx) {
    const last = runs[runs.length - 1];
    if (last && i <= last[1] + 1) last[1] = i;
    else runs.push([i, i]);
  }
  el.innerHTML = runs
    .map(([a, b]) => `<i style="--a:${(a / max).toFixed(5)};--w:${((b - a) / max).toFixed(5)}"></i>`)
    .join('');
  const scanned = tl.kind === 'season' ? [...alertCache.keys()].filter((k) => k.startsWith('days/')).length : 1;
  el.title =
    tl.kind === 'season'
      ? `Vạch đỏ: mốc có ≥ 1 điểm cảnh báo (đã quét ${scanned}/${SEASON_DAYS} ngày)`
      : 'Vạch đỏ: mốc có ≥ 1 điểm cảnh báo';
}

/** Quét nền các tệp ngày của mùa (lần lượt, từ ngày đang xem trở đi) để đánh dấu thanh thời gian. */
let scanning = false;
async function scanSeason() {
  const conn = (navigator as Navigator & { connection?: { saveData?: boolean } }).connection;
  if (scanning || !fpRules || !fpPoints.length || conn?.saveData) return;
  scanning = true;
  const start = Math.max(0, Math.floor((seasonTimeline.timeAt(state.i) - SEASON_START_UTC) / 86400000));
  for (let k = 0; k < SEASON_DAYS; k++) {
    const path = dayPath(SEASON_START_UTC + ((start + k) % SEASON_DAYS) * 86400000);
    if (alertCache.has(path)) continue;
    if (!state.fp) break;
    try {
      const f = store.has(path) ? await store.get(path) : new FramesTable((await httpFetcher(path)) as DayFile);
      recordAlerts(path, f);
    } catch {
      /* ngày thiếu tệp: bỏ qua */
    }
    await new Promise((r) => setTimeout(r, 40));
  }
  scanning = false;
}

async function loadAlerts(path: string): Promise<{ times: number[]; op: boolean[]; hs: boolean[] } | null> {
  let e = alertCache.get(path);
  if (e) return e;
  try {
    recordAlerts(path, await store.get(path));
  } catch {
    return null;
  }
  e = alertCache.get(path);
  return e ?? null;
}

let seeking = false;
let marksKey = '';
let scanStarted = false;
async function gotoNextAlert() {
  if (seeking || !fpOn()) return;
  seeking = true;
  const btn = document.getElementById('ck-nextalert') as HTMLButtonElement | null;
  if (btn) btn.disabled = true;
  const tl = state.timeline;
  const hs = state.compare;
  let found = -1;
  try {
    if (tl.kind === 'event') {
      const e = await loadAlerts(tl.locate(0).path);
      if (e) found = (hs ? e.hs : e.op).findIndex((a, k) => a && k > state.i);
    } else {
      showStatus('Đang tìm mốc có cảnh báo…');
      let i = state.i + 1;
      while (i < tl.steps && found < 0) {
        const ms = tl.timeAt(i);
        const e = await loadAlerts(dayPath(ms));
        const dayEnd = seasonIndexOf(Date.parse(`${new Date(ms).toISOString().slice(0, 10)}T00:00:00Z`) + 86400000);
        if (e) {
          const arr = hs ? e.hs : e.op;
          for (let k = 0; k < arr.length; k++) {
            const si = seasonIndexOf(e.times[k]);
            if (arr[k] && si >= i) {
              found = si;
              break;
            }
          }
        }
        i = dayEnd;
      }
      showStatus(null);
    }
  } finally {
    seeking = false;
    if (btn) btn.disabled = false;
  }
  if (found >= 0 && found < tl.steps) {
    state.i = found;
    update();
  } else flashStatus('Không còn mốc nào có điểm cảnh báo phía sau.');
}

let rLabel: maplibregl.Marker | undefined;

function drawSelection(stat: CircleStat | null) {
  if (!mapReady) return;
  const sel = state.sel;
  const circle = map.getSource('circle') as GeoJSONSource;
  const center = map.getSource('center') as GeoJSONSource;
  const maxcell = map.getSource('maxcell') as GeoJSONSource;
  if (!sel) {
    circle.setData(emptyFc());
    center.setData(emptyFc());
    maxcell.setData(emptyFc());
    rLabel?.remove();
    return;
  }
  const ring = circlePolygon(sel.lat, sel.lon, state.r).map(([la, lo]) => [lo, la]);
  // nhãn bán kính gắn trên viền vòng tròn (hướng đông-bắc)
  const dLat = (state.r / 111.32) * Math.SQRT1_2;
  const dLon = (state.r / (111.32 * Math.cos((sel.lat * Math.PI) / 180))) * Math.SQRT1_2;
  if (!rLabel) {
    const el = document.createElement('div');
    el.className = 'r-label';
    rLabel = new maplibregl.Marker({ element: el, anchor: 'center' });
  }
  rLabel.getElement().textContent = `r = ${String(state.r).replace('.', ',')} km`;
  rLabel.setLngLat([sel.lon + dLon, sel.lat + dLat]).addTo(map);
  circle.setData({ type: 'Feature', properties: {}, geometry: { type: 'Polygon', coordinates: [ring] } });
  center.setData({ type: 'Feature', properties: {}, geometry: { type: 'Point', coordinates: [sel.lon, sel.lat] } });
  if (stat?.maxCell != null) {
    const [w, s, e, n] = cellBounds(stat.maxCell);
    maxcell.setData({
      type: 'Feature',
      properties: {},
      geometry: { type: 'Polygon', coordinates: [[[w, s], [e, s], [e, n], [w, n], [w, s]]] },
    });
  } else maxcell.setData(emptyFc());
}

// ---------- chọn vị trí ----------

function updateWeights() {
  weights = state.sel ? circleWeights(state.sel.lat, state.sel.lon, state.r) : [];
}

function select(sel: Sel, fly: boolean) {
  state.sel = sel;
  updateWeights();
  if (fly && mapReady) map.flyTo({ center: [sel.lon, sel.lat], zoom: Math.max(map.getZoom(), 11), speed: 1.4 });
  if (state.tab !== 'news') state.tab = 'area';
  openDrawer();
  update();
}

function openDrawer() {
  $('panel').classList.add('open');
}

// ---------- cập nhật ----------

async function framesAt(ms: number): Promise<{ f: Frames; slot: number } | null> {
  const tl = state.timeline;
  let path: string;
  if (tl.kind === 'season') {
    const i = seasonIndexOf(ms);
    if (i < 0 || i >= tl.steps) return null;
    path = tl.locate(i).path;
  } else path = tl.locate(0).path;
  try {
    const f = await store.get(path);
    const slot = f.slotOf(ms);
    return slot < 0 ? null : { f, slot };
  } catch {
    return null;
  }
}

async function update() {
  const seq = ++renderSeq;
  writeHash();
  renderClock();
  renderControls();
  renderLegend();
  const tl = state.timeline;
  const ms = tl.timeAt(state.i);
  const loading = !store.has(tl.locate(state.i).path);
  if (loading) showStatus('Đang tải dữ liệu…');
  const hold = fpRules ? holdSteps(fpRules, state.compare) : 0;
  const [cur, n30, n60, earlier] = await Promise.all([
    framesAt(ms),
    framesAt(ms + 30 * 60000),
    framesAt(ms + 60 * 60000),
    // mốc xa nhất cần cho giữ icon; khác tệp (ngày hôm trước) thì tải thêm
    hold && fpOn() ? framesAt(ms - hold * STEP_MS) : Promise.resolve(null),
  ]);
  if (seq !== renderSeq) return;
  showStatus(cur ? null : 'Không có dữ liệu ở mốc này.');
  store.prefetch(tl.neighbours(state.i));
  drawField(cur?.f ?? null, cur?.slot ?? -1);
  drawIcons(cur?.f ?? null, cur?.slot ?? -1);
  drawFloodPoints(cur?.f ?? null, cur?.slot ?? -1, earlier && earlier.f !== cur?.f ? earlier.f : null);
  if (marksKey !== `${state.timeline.id}|${state.compare}|${fpOn()}`) {
    marksKey = `${state.timeline.id}|${state.compare}|${fpOn()}`;
    scheduleMarks();
  }
  if (fpOn() && state.timeline.kind === 'season' && !scanStarted) {
    scanStarted = true;
    window.setTimeout(scanSeason, 1500);
  }
  const area = cur ? areaStats(cur, [cur, n30, n60]) : null;
  drawSelection(area?.frames[FRAMES.indexOf(state.frame)].p25 ?? null);
  renderTabs(area);
}

interface FrameStat {
  frame: Frame;
  p25: CircleStat;
  p76: CircleStat;
  reason: string;
  heavyCells: number;
  observed: CircleStat | null;
}

interface AreaStats {
  frames: FrameStat[];
  gcIcon: string;
  imIcon: string;
  a6h: CircleStat;
  a24h: CircleStat;
  a6hH: CircleStat;
  a24hH: CircleStat;
  cells: Set<number>;
}

const ICON_RANK: Record<string, number> = { no_data: -1, none: 0, possible: 1, high: 2 };

function areaStats(cur: { f: Frames; slot: number }, obs: ({ f: Frames; slot: number } | null)[]): AreaStats | null {
  const sel = state.sel;
  if (!sel) return null;
  const { f, slot } = cur;
  const st = (fn: (id: number) => number | null) => circleStat(sel.lat, sel.lon, weights, fn);
  const frames = FRAMES.map((L, k): FrameStat => {
    const o = obs[k];
    let reason = '';
    for (const { id } of weights) {
      const r = f.reason(reasonKey(state.model, L), slot, id);
      if (r) {
        reason = r;
        break;
      }
    }
    return {
      frame: L,
      p25: st((id) => f.value(probCol(state.model, '2p5', L), slot, id)),
      p76: st((id) => f.value(probCol(state.model, '7p6', L), slot, id)),
      reason,
      heavyCells: weights.filter(({ id }) => f.value(`display_heavy_F${L}`, slot, id) === 1).length,
      observed: o ? st((id) => o.f.value('label_mmh', o.slot, id)) : null,
    };
  });
  let gc = 'no_data';
  let im = 'no_data';
  for (const { id } of weights) {
    const a = f.icon('icon', slot, id);
    const b = f.icon('icon_hindsight', slot, id);
    if (ICON_RANK[a] > ICON_RANK[gc]) gc = a;
    if (ICON_RANK[b] > ICON_RANK[im]) im = b;
  }
  return {
    frames,
    gcIcon: gc,
    imIcon: im,
    a6h: st((id) => f.value('a6h_mm', slot, id)),
    a24h: st((id) => f.value('a24h_mm', slot, id)),
    a6hH: st((id) => f.value('a6h_mm_hindsight', slot, id)),
    a24hH: st((id) => f.value('a24h_mm_hindsight', slot, id)),
    cells: new Set(weights.map((w) => w.id)),
  };
}

// ---------- giao diện ----------

function renderBanner() {
  const el = $('banner');
  const notes = T.BANNER_NOTES.map((n) => `<li data-note="${n.id}">${esc(n.text)}</li>`).join('');
  el.innerHTML = `
    <div class="bn-logo" aria-hidden="true"><svg width="16" height="16" viewBox="0 0 16 16"><path d="M8 1C5 6 3 8.5 3 10.5a5 5 0 0 0 10 0C13 8.5 11 6 8 1z" fill="#fff"/></svg></div>
    <div class="bn-text">
      <strong class="bn-title">${esc(T.TITLE)}</strong>
      <span class="bn-product">${esc(T.PRODUCT)}</span>
      <button id="bn-toggle" class="bn-btn" aria-haspopup="dialog" aria-expanded="false">⚠ Lưu ý dữ liệu</button>
    </div>`;
  const dlg = $<HTMLDialogElement>('notes');
  dlg.innerHTML = `
    <div class="nt-head"><h2 id="notes-title">Lưu ý dữ liệu</h2><button class="nt-close" aria-label="Đóng">×</button></div>
    <div class="nt-body">
      <p class="nt-lead">${esc(manifest.banner.vi)}</p>
      <h3>Ghi chú theo mốc thời gian</h3>
      <ul>${notes}</ul>
      <h3>Cách đọc bản đồ</h3>
      <ul>
        <li>${esc(T.PROB_NOTE)}</li>
        <li>Icon là ${esc(T.ICON_NOTE)}.</li>
        <li>${esc(T.ICON_GC_NOTE[0].toUpperCase() + T.ICON_GC_NOTE.slice(1))}.</li>
        <li>${esc(T.HEAVY_NOTE)}</li>
      </ul>
      <p class="muted small">Chi tiết nguồn, mô hình và giới hạn: tab <button class="link" id="nt-src">Nguồn dữ liệu</button>.</p>
    </div>`;
  const setOpen = (open: boolean) => {
    state.bannerOpen = open;
    $('bn-toggle').setAttribute('aria-expanded', String(open));
    if (open && !dlg.open) dlg.showModal();
    if (!open && dlg.open) dlg.close();
  };
  $('bn-toggle').onclick = () => setOpen(true);
  dlg.querySelector<HTMLButtonElement>('.nt-close')!.onclick = () => setOpen(false);
  dlg.addEventListener('close', () => setOpen(false));
  dlg.addEventListener('click', (e) => {
    if (e.target === dlg) setOpen(false); // bấm ra nền mờ
  });
  $('nt-src').onclick = () => {
    setOpen(false);
    state.tab = 'sources';
    openDrawer();
    update();
  };
}

function renderStatic() {
  // ô tìm: phường/xã, đường/phố (streets.json, tải khi cần) và điểm ngập
  $('search').innerHTML = `
    <label for="q" class="sr">${esc(T.SEARCH_LABEL)}</label>
    <input id="q" type="search" autocomplete="off" placeholder="${esc(T.SEARCH_PLACEHOLDER)}" />
    <ul id="q-res" role="listbox" hidden></ul>`;
  const q = $<HTMLInputElement>('q');
  const res = $('q-res');
  let hits: Place[] = [];
  let streets: Street[] = [];
  let ix: SearchIndex = buildIndex(wards, streets, fpAll);
  let streetsReq: Promise<void> | null = null;
  const loadStreets = () =>
    (streetsReq ??= httpFetcher('streets.json')
      .then((d) => {
        streets = (d as StreetsDoc).streets;
        ix = buildIndex(wards, streets, fpAll);
        if (q.value.trim()) run();
      })
      .catch((e) => console.warn('Không tải được danh mục đường/phố:', (e as Error).message)));
  const pick = (h: Place) => {
    q.value = h.name;
    res.hidden = true;
    select({ lat: h.lat, lon: h.lon, name: h.name }, h.kind === 'ward');
    if (h.kind === 'street' && mapReady) {
      const [w, s, e, n] = h.bbox;
      map.fitBounds([[w, s], [e, n]], { padding: 80, maxZoom: 15, minZoom: 12, speed: 1.4 });
    }
    if (h.kind === 'fp') {
      if (mapReady) map.flyTo({ center: [h.lon, h.lat], zoom: Math.max(map.getZoom(), 14), speed: 1.4 });
      openFpPopup(h.id);
    }
  };
  const group: Record<Place['kind'], string> = { ward: 'Phường/xã', street: 'Đường/phố', fp: 'Điểm ngập' };
  const run = () => {
    hits = searchPlaces(ix, q.value);
    let last = '';
    res.innerHTML = hits.length
      ? hits
          .map((h, k) => {
            const head = h.kind !== last ? `<li class="q-grp" aria-hidden="true">${esc(group[h.kind])}</li>` : '';
            last = h.kind;
            const sub = h.kind === 'ward' ? '' : ` <span class="q-sub">${esc(h.sub)}</span>`;
            return `${head}<li role="option" data-k="${k}" class="q-${h.kind}">${esc(h.name)}${sub}</li>`;
          })
          .join('')
      : `<li class="muted">${esc(streetsReq && !streets.length ? T.SEARCH_LOADING : T.SEARCH_NONE)}</li>`;
    res.hidden = q.value.trim() === '';
  };
  q.onfocus = () => void loadStreets();
  q.oninput = () => {
    void loadStreets();
    run();
  };
  q.onkeydown = (e) => {
    if (e.key === 'Enter' && hits[0]) pick(hits[0]);
    if (e.key === 'Escape') res.hidden = true;
  };
  res.onclick = (e) => {
    const k = (e.target as HTMLElement).closest<HTMLElement>('[data-k]')?.dataset.k;
    if (k !== undefined) pick(hits[Number(k)]);
  };
  $('drawer-handle').onclick = () => $('panel').classList.toggle('open');
}

let controlsKey = '';
function renderControls() {
  const key = `${state.frame}|${state.thr}|${state.compare}|${state.r}|${state.fp}`;
  if (key === controlsKey) return;
  controlsKey = key;
  const chips = FRAMES.map(
    (L, k) => `<button class="chip ${state.frame === L ? 'on' : ''}" data-frame="${L}" aria-pressed="${state.frame === L}">${T.FRAME_LABELS[k]}</button>`,
  ).join('');
  $('mapctl').innerHTML = `
    <div>
      <div class="ctl-label" id="lb-frame">Mốc dự báo</div>
      <div class="seg dark" role="group" aria-labelledby="lb-frame">${chips}</div>
    </div>
    <div>
      <div class="ctl-label" id="lb-thr">Ngưỡng cường độ mưa</div>
      <div class="seg blue" role="group" aria-labelledby="lb-thr">
        <button class="chip ${state.thr === '2p5' ? 'on' : ''}" data-thr="2p5" aria-pressed="${state.thr === '2p5'}">${T.LIGHT_LABEL}</button>
        <button class="chip ${state.thr === '7p6' ? 'on' : ''}" data-thr="7p6" aria-pressed="${state.thr === '7p6'}">${T.HEAVY_LABEL}</button>
      </div>
    </div>
    <label class="ctl-row switch"><span>So với thực tế (IMERG, hậu kiểm)</span><input type="checkbox" role="switch" id="cmp" ${state.compare ? 'checked' : ''}/></label>
    <label class="ctl-row switch fp-switch"><span><span class="ic fp possible" aria-hidden="true"></span>${esc(T.FP_LAYER_LABEL)}</span><input type="checkbox" role="switch" id="fp" ${state.fp ? 'checked' : ''} ${fpRules ? '' : 'disabled'}/></label>
    <label class="ctl-row rad"><span>Bán kính</span><input id="rad" type="range" min="1" max="5" step="0.5" value="${state.r}"/><b>${String(state.r).replace('.', ',')} km</b></label>`;
  $('mapctl').querySelectorAll<HTMLButtonElement>('[data-frame]').forEach((b) => {
    b.onclick = () => {
      state.frame = Number(b.dataset.frame) as Frame;
      update();
    };
  });
  $('mapctl').querySelectorAll<HTMLButtonElement>('[data-thr]').forEach((b) => {
    b.onclick = () => {
      state.thr = b.dataset.thr as Thr;
      update();
    };
  });
  $<HTMLInputElement>('cmp').onchange = (e) => {
    state.compare = (e.target as HTMLInputElement).checked;
    update();
  };
  $<HTMLInputElement>('fp').onchange = (e) => {
    state.fp = (e.target as HTMLInputElement).checked;
    if (!state.fp) {
      fpPopup?.remove();
      fpPopupId = null;
    } else if (state.timeline.kind === 'season') scanSeason();
    update();
  };
  $<HTMLInputElement>('rad').onchange = (e) => {
    state.r = Number((e.target as HTMLInputElement).value);
    updateWeights();
    update();
  };
}

let legendKey = '';
function renderLegend() {
  const key = `${state.frame}|${state.thr}|${state.compare}|${state.model}|${fpOn()}`;
  if (key === legendKey) return;
  legendKey = key;
  const model = state.model === 'v1' ? 'v1 (chính thức)' : 'p4h (ứng viên)';
  const thr = state.thr === '2p5' ? T.LIGHT_LABEL : T.HEAVY_LABEL;
  const bar = BINS.map((b) => `<i style="background:rgba(${b.color.join(',')},0.75)" title="${esc(b.label)}"></i>`).join('');
  const ticks = ['10', '20', '35', '≥ 50 %'].map((t) => `<span>${t}</span>`).join('');
  $('legend').innerHTML = `
    <div class="lg-head">
      <span class="lg-title">Xác suất mưa ${esc(thr)}</span>
      <button class="help" aria-label="Giải thích chú giải">?<span class="tip" role="tooltip">${esc(T.PROB_NOTE)}<br><br>${esc(BINS[3].label)}.<br><br>Icon: ${esc(T.ICON_NOTE)}.</span></button>
    </div>
    <div class="lg-sub">${esc(model)} · ${T.FRAME_LABELS[FRAMES.indexOf(state.frame)]}</div>
    <div class="lg-bar" role="img" aria-label="${esc(BINS.map((b) => b.label).join(', '))}">${bar}</div>
    <div class="lg-ticks">${ticks}</div>
    ${state.thr === '7p6' ? `<div class="warn">${esc(T.HEAVY_NOTE)}</div>` : ''}
    <div class="lg-icons">
      <span><span class="ic gc">!</span> Icon GC</span>
      ${state.compare ? '<span><span class="ic im"><span>!</span></span> Icon IMERG</span>' : ''}
    </div>
    ${
      fpOn()
        ? `<div class="lg-icons lg-fp">
      <span><span class="ic fp possible" aria-hidden="true"></span> Điểm: có thể</span>
      <span><span class="ic fp high" aria-hidden="true"></span> Điểm: cao</span>
    </div>`
        : ''
    }
    <div class="lg-fpnote">${esc(T.FP_NOTE)}</div>`;
}

let clockKey = '';

const ICON_PLAY = '<svg viewBox="0 0 16 16" fill="currentColor" aria-hidden="true"><path d="M4 2.5v11l9.5-5.5z"/></svg>';
const ICON_PAUSE = '<svg viewBox="0 0 16 16" fill="currentColor" aria-hidden="true"><rect x="3.5" y="2.5" width="3" height="11" rx="1"/><rect x="9.5" y="2.5" width="3" height="11" rx="1"/></svg>';
const ICON_PREV = '<svg viewBox="0 0 16 16" fill="currentColor" aria-hidden="true"><path d="M12 3v10L5 8z"/><rect x="3" y="3" width="2" height="10" rx="1"/></svg>';
const ICON_NEXT = '<svg viewBox="0 0 16 16" fill="currentColor" aria-hidden="true"><path d="M4 3v10l7-5z"/><rect x="11" y="3" width="2" height="10" rx="1"/></svg>';

function sliderFill(sl: HTMLInputElement) {
  const max = Number(sl.max) || 1;
  sl.style.setProperty('--p', `${(Number(sl.value) / max) * 100}%`);
}

/** Dựng dock thời gian khi đổi dòng thời gian; các lần khác chỉ cập nhật chữ, thanh trượt, nút chạy. */
function renderClock() {
  const tl = state.timeline;
  const ms = tl.timeAt(state.i);
  if (clockKey === tl.id) {
    $('ck-now').textContent = formatLocal(ms);
    const sl = $<HTMLInputElement>('ck-slider');
    if (document.activeElement !== sl) sl.value = String(state.i);
    sliderFill(sl);
    const pb = $('ck-play');
    pb.innerHTML = state.playing ? ICON_PAUSE : ICON_PLAY;
    pb.setAttribute('aria-label', state.playing ? 'Tạm dừng' : 'Chạy');
    return;
  }
  clockKey = tl.id;
  const range =
    tl.kind === 'season' ? 'Replay 01/05–31/10/2025, bước 30 phút' : `Sự kiện: <b>${esc(T.EVENT_LABELS[tl.id] ?? tl.id)}</b>`;
  const shortcuts: string[] = [];
  for (const ev of events) {
    if (ev.id === 'wettest3') {
      for (const d of ev.days_local)
        shortcuts.push(`<option value="day:${d}">${T.EVENT_LABELS.wettest3}: ${d.slice(8)}/${d.slice(5, 7)}/${d.slice(0, 4)}</option>`);
    } else shortcuts.push(`<option value="ev:${ev.id}">${esc(T.EVENT_LABELS[ev.id] ?? ev.id)}</option>`);
  }
  // mùa: nhãn đầu/cuối theo phạm vi replay 01/05–31/10/2025; sự kiện: giờ VN của mốc đầu/cuối
  const end = (k: number) => {
    if (tl.kind === 'season') return k === 0 ? '01/05/2025' : '31/10/2025';
    const p = localParts(tl.timeAt(k));
    return `${p.time} ${p.dmy.slice(0, 5)}`;
  };
  $('clock').innerHTML = `
    <div class="ck-top">
      <div class="ck-time"><span id="ck-now" aria-live="polite">${esc(formatLocal(ms))}</span><span class="ck-range">${range}</span></div>
      ${tl.kind === 'event' ? '<button id="ck-season" class="link">← Về mùa 2025</button>' : ''}
      <button id="ck-nextalert" class="ck-alert" title="${esc(T.FP_NEXT_LABEL)}" ${fpOn() ? '' : 'hidden'}><span class="ic fp high" aria-hidden="true"></span>${esc(T.FP_NEXT_LABEL)}</button>
      <select id="ck-ev" aria-label="Lối tắt đợt mưa">
        <option value="">Lối tắt đợt mưa…</option>${shortcuts.join('')}
      </select>
    </div>
    <div class="ck-row">
      <button id="ck-prev" class="ck-btn" aria-label="Lùi 30 phút" title="Lùi 30 phút">${ICON_PREV}</button>
      <button id="ck-play" class="ck-btn" aria-label="${state.playing ? 'Tạm dừng' : 'Chạy'}">${state.playing ? ICON_PAUSE : ICON_PLAY}</button>
      <button id="ck-next" class="ck-btn" aria-label="Tiến 30 phút" title="Tiến 30 phút">${ICON_NEXT}</button>
      <div class="ck-track">
        <div id="ck-marks" aria-hidden="true"></div>
        <input id="ck-slider" type="range" min="0" max="${tl.steps - 1}" value="${state.i}" aria-label="Thời điểm" />
        <div class="ck-ends"><span>${esc(end(0))}</span><span>${esc(end(tl.steps - 1))}</span></div>
      </div>
    </div>`;
  $('ck-prev').onclick = () => step(-1);
  $('ck-next').onclick = () => step(1);
  $('ck-play').onclick = () => togglePlay();
  $('ck-nextalert').onclick = () => gotoNextAlert();
  scheduleMarks();
  const sl = $<HTMLInputElement>('ck-slider');
  sliderFill(sl);
  sl.oninput = () => {
    $('ck-now').textContent = formatLocal(tl.timeAt(Number(sl.value)));
    sliderFill(sl);
  };
  sl.onchange = () => {
    state.i = Number(sl.value);
    update();
  };
  $<HTMLSelectElement>('ck-ev').onchange = (e) => {
    const v = (e.target as HTMLSelectElement).value;
    if (v.startsWith('day:')) jumpLocalDay(v.slice(4));
    else if (v.startsWith('ev:')) jumpEvent(v.slice(3));
    (e.target as HTMLSelectElement).value = '';
  };
  if (tl.kind === 'event') $('ck-season').onclick = () => leaveEvent();
}

function step(d: number) {
  const n = state.timeline.steps;
  state.i = (state.i + d + n) % n;
  update();
}

function togglePlay() {
  state.playing = !state.playing;
  if (playTimer) window.clearInterval(playTimer);
  playTimer = undefined;
  if (state.playing) {
    let busy = false;
    playTimer = window.setInterval(async () => {
      if (busy) return;
      busy = true;
      state.i = (state.i + 1) % state.timeline.steps;
      await update();
      busy = false;
    }, 700);
  }
  renderClock();
}

function jumpLocalDay(d: string) {
  if (state.timeline.kind !== 'season') leaveEvent(false);
  state.i = seasonIndexOf(Date.parse(`${d}T00:00:00Z`) - 7 * 3600000);
  update();
}

async function jumpEvent(id: string) {
  const ev = events.find((e) => e.id === id);
  if (!ev) return;
  if (ev.file) {
    await enterEvent(id, true);
    return;
  }
  if (state.timeline.kind !== 'season') leaveEvent(false);
  state.i = seasonIndexOf(parseUtc(ev.t0_utc_from!));
  update();
}

async function enterEvent(id: string, doUpdate: boolean) {
  const ev = events.find((e) => e.id === id && e.file);
  if (!ev) {
    state.timeline = seasonTimeline;
    return;
  }
  showStatus('Đang tải sự kiện…');
  const f = await store.get(ev.file!);
  state.timeline = eventTimeline(id, ev.file!, f.times);
  const k = pendingT === null ? -1 : f.times.indexOf(pendingT);
  pendingT = null;
  state.i = k >= 0 ? k : 0;
  if (doUpdate) update();
}

function leaveEvent(doUpdate = true) {
  state.timeline = seasonTimeline;
  state.i = seasonIndexOf(Date.UTC(2025, 8, 30, 1, 0));
  if (doUpdate) update();
}

function renderTabs(area: AreaStats | null) {
  const tabs: [Tab, string][] = [
    ['area', 'Khu vực của bạn'],
    ['news', 'Bản tin'],
    ['sources', 'Nguồn dữ liệu'],
  ];
  if ($('tabs').dataset.tab !== state.tab) {
    $('tabs').dataset.tab = state.tab;
    $('tabs').innerHTML = tabs
    .map(([k, l]) => `<button role="tab" aria-selected="${state.tab === k}" class="${state.tab === k ? 'on' : ''}" data-tab="${k}">${l}</button>`)
    .join('');
  $('tabs').querySelectorAll<HTMLButtonElement>('[data-tab]').forEach((b) => {
    b.onclick = () => {
      state.tab = b.dataset.tab as Tab;
      update();
    };
  });
  }
  const body = $('tabbody');
  if (state.tab !== 'sources') body.dataset.key = '';
  const srcKey = `sources|${state.model}`;
  if (state.tab === 'area') {
    body.innerHTML = areaHtml(area);
    const det = body.querySelector<HTMLDetailsElement>('details.explain');
    if (det) det.ontoggle = () => (state.explainOpen = det.open);
    body.querySelectorAll<HTMLButtonElement>('[data-fp]').forEach((b) => {
      b.onclick = () => {
        const p = fpPoints.find((x) => x.id === b.dataset.fp);
        if (!p || !mapReady) return;
        map.flyTo({ center: [p.lon, p.lat], zoom: Math.max(map.getZoom(), 13), speed: 1.4 });
        openFpPopup(p.id);
      };
    });
  } else if (state.tab === 'news') body.innerHTML = newsHtml(area);
  else if (body.dataset.key !== srcKey) {
    body.dataset.key = srcKey;
    body.innerHTML = sourcesHtml();
    body.querySelectorAll<HTMLInputElement>('input[name=model]').forEach((r) => {
      r.onchange = () => {
        state.model = r.value as Model;
        update();
      };
    });
  }
}

const rgb = (c: readonly number[]) => `rgb(${c.join(',')})`;
const km = () => String(state.r).replace('.', ',');

function frameCard(fs: FrameStat, k: number): string {
  const main = state.thr === '2p5' ? fs.p25 : fs.p76;
  const other = state.thr === '2p5' ? fs.p76 : fs.p25;
  const otherLabel = state.thr === '2p5' ? T.HEAVY_LABEL : T.LIGHT_LABEL;
  const b = binOf(main.mean);
  const w = main.mean === null ? 0 : Math.max(2, Math.min(100, main.mean));
  const value = main.mean === null ? '—' : `${Math.round(main.mean)}<small> %</small>`;
  const max = main.mean === null ? '' : `<div class="mx">cao nhất ${pct(main.max)}${main.maxDir ? ` (${esc(main.maxDir)})` : ''}</div>`;
  const why = main.mean === null ? `<div class="why">${esc(T.REASON_TEXT[fs.reason] ?? fs.reason)}</div>` : '';
  const partial =
    main.mean !== null && main.coverage < 0.99
      ? `<div class="why">${Math.round((1 - main.coverage) * 100)} % diện tích vòng tròn không có giá trị (${esc(T.REASON_TEXT[fs.reason] ?? fs.reason)})</div>`
      : '';
  const heavy = `<div class="heavy">${esc(otherLabel)}: <b>${pct(other.mean)}</b>${fs.heavyCells ? ` · mưa to (thử nghiệm) ở ${fs.heavyCells} ô` : ''}</div>`;
  const obs = state.compare
    ? `<div class="obs">Thực tế (IMERG) ${esc(localParts(state.timeline.timeAt(state.i) + fs.frame * 60000).time)}: ${
        fs.observed?.mean != null ? `<b>${fs.observed.mean.toFixed(1).replace('.', ',')} mm/h</b>` : '—'
      }</div>`
    : '';
  return `<div class="fr ${state.frame === fs.frame ? 'cur' : ''}">
      <div class="fr-h"><span>${T.AREA_FRAME_LABELS[k]}</span>${state.frame === fs.frame ? '<span aria-label="đang xem">●</span>' : ''}</div>
      <div class="fr-v">${value}</div>
      <div class="bar" aria-hidden="true"><i style="width:${w}%;background:${b >= 0 ? rgb(BINS[b].color) : '#cbd5e1'}"></i></div>
      ${max}${heavy}${why}${partial}${obs}
    </div>`;
}

function trendHtml(a: AreaStats): string {
  const pick = (fs: FrameStat) => (state.thr === '2p5' ? fs.p25 : fs.p76).mean;
  const v0 = pick(a.frames[0]);
  const v60 = pick(a.frames[2]);
  if (v0 === null || v60 === null) return '';
  const d = v60 - v0;
  if (Math.abs(d) < 5) return '<span class="trend">→ ổn định</span>';
  return d > 0
    ? `<span class="trend up">↗ tăng ${Math.round(d)} điểm %</span>`
    : `<span class="trend down">↘ giảm ${Math.round(-d)} điểm %</span>`;
}

function accCell(label: string, s: CircleStat): string {
  return `<div><span>${label}</span><b>${s.mean === null ? '—' : mm(s.mean)}</b>${
    s.mean !== null ? `<em>cao nhất ${mm(s.max)}${s.maxDir ? ` (${esc(s.maxDir)})` : ''}</em>` : ''
  }</div>`;
}

function areaHtml(a: AreaStats | null): string {
  const sel = state.sel;
  if (!sel) return '<p class="empty">Bấm vào bản đồ hoặc tìm phường/xã để xem khu vực.</p>';
  const head = `<h2>${esc(sel.name)}</h2><p class="sub">Vòng tròn bán kính ${km()} km · mô hình ${state.model === 'v1' ? 'v1 (chính thức)' : 'p4h (ứng viên)'}</p>`;
  if (!a) return `${head}<p class="empty">Không có dữ liệu ở mốc này.</p>`;
  const thr = state.thr === '2p5' ? T.LIGHT_LABEL : T.HEAVY_LABEL;
  const cards = a.frames.map(frameCard).join('');
  const alert = a.gcIcon === 'possible' || a.gcIcon === 'high' || (state.compare && (a.imIcon === 'possible' || a.imIcon === 'high'));
  const status = `
    <div class="status-card ${alert ? 'alert' : ''}">
      <div class="st-head"><span class="ic gc">!</span><b>Icon GC (vận hành)</b><span class="lvl ${a.gcIcon === 'high' ? 'high' : ''}">${esc(T.ICON_TEXT[a.gcIcon])}</span></div>
      <div class="acc">${accCell('Mưa tích lũy 6 h', a.a6h)}${accCell('Mưa tích lũy 24 h', a.a24h)}</div>
      ${
        state.compare
          ? `<div class="st-im"><div class="st-head"><span class="ic im"><span>!</span></span><b>Icon IMERG (hậu kiểm)</b><span class="lvl ${a.imIcon === 'high' ? 'high' : ''}">${esc(T.ICON_TEXT[a.imIcon])}</span></div>
             <div class="acc" style="margin-top:8px">${accCell('Mưa 6 h', a.a6hH)}${accCell('Mưa 24 h', a.a24hH)}</div></div>`
          : ''
      }
      <p class="st-note">Icon là ${esc(T.ICON_NOTE)}.</p>
    </div>`;
  const explain = `
    <details class="explain" ${state.explainOpen ? 'open' : ''}>
      <summary>Giải thích cách tính & giới hạn mô hình</summary>
      <div class="body">
        <p class="note">${esc(T.CIRCLE_NOTE)}</p>
        <p class="note">${esc(T.PROB_NOTE)}</p>
        <p class="note">${esc(T.ICON_GC_NOTE[0].toUpperCase() + T.ICON_GC_NOTE.slice(1))}.</p>
        ${state.thr === '7p6' ? `<p class="note">${esc(T.HEAVY_NOTE)}</p>` : ''}
      </div>
    </details>`;
  return `${head}
    <div class="sec-head"><h3>Xác suất mưa ${esc(thr)}</h3>${trendHtml(a)}</div>
    <div class="frames">${cards}</div>
    <div class="sec-head"><h3>Mưa tích lũy quan trắc</h3></div>
    ${status}${fpAreaHtml(sel)}${explain}`;
}

function fpAreaHtml(sel: Sel): string {
  if (!fpOn()) return '';
  const s = nearbyAlerts(fpPoints, fpLevels, sel.lat, sel.lon, state.r, 5);
  const mode = state.compare ? fpRules!.hindsight.label : fpRules!.operational.label;
  const list = s.nearest.length
    ? `<ul class="fp-list">${s.nearest
        .map(
          ({ p, level, km: d }) =>
            `<li><button class="fp-item" data-fp="${esc(p.id)}"><span class="ic fp ${level}" aria-hidden="true"></span><span class="fp-n">${esc(p.name)}</span><span class="fp-d">${d.toFixed(1).replace('.', ',')} km</span></button></li>`,
        )
        .join('')}</ul>`
    : '';
  return `<div class="fp-card ${s.high ? 'high' : s.possible ? 'alert' : ''}">
      <div class="st-head"><span class="ic fp ${s.high ? 'high' : 'possible'}" aria-hidden="true"></span><b>${esc(T.FP_LAYER_LABEL)}</b></div>
      <p class="fp-count">Điểm có nguy cơ úng ngập trong bán kính ${km()} km: <b class="y">${s.possible} vàng</b> / <b class="r">${s.high} đỏ</b> <span class="muted">· ${esc(mode)}</span></p>
      ${list}
      <p class="st-note">${esc(T.FP_NOTE)}</p>
    </div>`;
}

const CONF_TEXT: Record<string, string> = { high: 'Tin cậy cao', medium: 'Tin cậy vừa', low: 'Tin cậy thấp' };
const REVIEW_TEXT: Record<string, string> = { auto_checked: 'đã kiểm tự động', ai_reviewed: 'AI đã duyệt' };

function newsHtml(a: AreaStats | null): string {
  const note = `<p class="note strong">${esc(T.NEWS_NOTE)}.</p>`;
  if (!state.sel || !a) return `${note}<p class="empty">Chọn một vị trí để xem tin trong vòng tròn.</p>`;
  const d = localParts(state.timeline.timeAt(state.i)).date;
  const list = filterNews(news, a.cells, d, 2);
  const head = `<h2>Bản tin quanh ${esc(state.sel.name)}</h2><p class="sub">Tin có ô mưa trong vòng ${km()} km, ngày ${d.slice(8)}/${d.slice(5, 7)}/${d.slice(0, 4)} ± 2 ngày · ${list.length} tin</p>`;
  if (!list.length) return `${note}${head}<p class="empty">Không có tin phù hợp. Không có tin không có nghĩa là không có mưa hay ngập.</p>`;
  const items = list
    .map((it) => {
      const bits = [
        it.rain_period_text && it.rain_period_text !== it.temporal_text ? esc(it.rain_period_text) : '',
        it.flood_depth_text ? `độ sâu: ${esc(it.flood_depth_text)}` : '',
      ].filter(Boolean);
      let host = '';
      try {
        host = new URL(it.source_uri).hostname;
      } catch {
        host = it.source_name;
      }
      const badge =
        it.rainfall_mm != null
          ? `<div class="mm-badge" title="Lượng mưa theo bản tin"><small>mưa</small>${String(it.rainfall_mm).replace('.', ',')} mm</div>`
          : '';
      const conf = CONF_TEXT[it.confidence] ?? it.confidence;
      const rev = REVIEW_TEXT[it.review_effective] ?? it.review_effective;
      return `<li class="news">
        <div class="nw-h">
          <div class="nw-t">
            <span class="tag">${esc(T.EVENT_TYPE_TEXT[it.event_type] ?? it.event_type)}</span>
            <b>${esc(it.feature_name ?? it.location_text_verbatim ?? 'Hà Nội')}</b>
            <span class="nw-when">${esc(it.temporal_text ?? it.event_date_start ?? '')}</span>
          </div>
          ${badge}
        </div>
        ${bits.length ? `<div class="nw-meta">${bits.join(' · ')}</div>` : ''}
        <div class="nw-foot">
          <span class="pill ${esc(it.confidence)}">${esc(conf)} · ${esc(rev)}</span>
          <span>Nguồn: <a href="${esc(it.source_uri)}" target="_blank" rel="noopener noreferrer">${esc(it.source_name)}</a> (${esc(host)})</span>
        </div>
      </li>`;
    })
    .join('');
  return `${note}${head}<ul class="newslist">${items}</ul>`;
}

function fpSourcesHtml(): string {
  if (!fpAll.length) return '';
  const unresolved = fpAll.filter((p) => !isMapped(p));
  const srcs = sourceCounts(fpAll)
    .filter((x) => safeUrl(x.url))
    .map(
      ({ url, n }) =>
        `<li><a href="${esc(url)}" target="_blank" rel="noopener noreferrer">${esc(hostOf(url))}</a> <span class="muted">${esc(slugOf(url))} — <b>${n} điểm</b></span></li>`,
    )
    .join('');
  return `
    <h2>${esc(T.FP_LAYER_LABEL)}</h2>
    <p class="note">${fpAll.length} điểm trong danh sách; ${fpPoints.length} điểm có toạ độ được vẽ. Toạ độ phần lớn là gần đúng (theo tên phố/khu, Nominatim). ${esc(T.FP_NOTE)}</p>
    <h3>Văn bản / bài nguồn (${sourceCounts(fpAll).length})</h3>
    <ul class="attr fp-srclist">${srcs}</ul>
    <details class="explain fp-unres">
      <summary>Chưa xác định được toạ độ: ${unresolved.length} điểm (không vẽ trên bản đồ)</summary>
      <div class="body"><ul>${unresolved.map((p) => `<li>${esc(p.name)}${p.ward ? ` <span class="muted">(${esc(p.ward)})</span>` : ''}</li>`).join('')}</ul></div>
    </details>`;
}

function sourcesHtml(): string {
  const at = manifest.attribution;
  return `
    <h2>Mô hình</h2>
    <label class="radio"><input type="radio" name="model" value="v1" ${state.model === 'v1' ? 'checked' : ''}/> <b>v1 — chính thức</b> (47 ô thành phố)</label>
    <label class="radio"><input type="radio" name="model" value="p4h" ${state.model === 'p4h' ? 'checked' : ''}/> <b>model_p4h — ứng viên</b> (chỉ demo, 137 ô; trống 12–31/10/2025)</label>
    <p class="note">Sản phẩm: ${esc(T.PRODUCT)}. ${esc(T.PROB_NOTE)}</p>
    <h2>Ghi nguồn</h2>
    <ul class="attr">
      <li>${esc(at.replay)}</li>
      <li>${esc(at.himawari9)}</li>
      <li>Ranh giới phường/xã: ${esc(at.wards)}</li>
      <li>Ranh giới thành phố: ${esc(at.boundary)}</li>
      <li>Bản đồ nền: OpenFreeMap — © OpenStreetMap contributors (ODbL), OpenMapTiles</li>
      <li>${esc(T.FP_ATTRIBUTION)}${fpRules ? ` · luật cảnh báo điểm: ${esc(fpRules.status.startsWith('provisional') ? `ngưỡng tạm thời${fpRules.status === 'provisional' ? '' : ` (${fpRules.status.slice(12)})`}` : fpRules.status)}` : ''}</li>
    </ul>
    ${fpSourcesHtml()}
    <h2>Lưu ý dữ liệu</h2>
    <p>${esc(manifest.banner.vi)}</p>
    <ul>${T.BANNER_NOTES.map((n) => `<li>${esc(n.text)}</li>`).join('')}</ul>
    <h2>Giới hạn</h2>
    <ul>${T.LIMITS.map((l) => `<li>${esc(l)}</li>`).join('')}</ul>
    <p class="muted small">Schema ${esc(manifest.schema)} · gói ${esc((manifest.source as { package?: string })?.package ?? '')} · run ${esc((manifest.source as { run_id?: string })?.run_id ?? '')}</p>`;
}

// ---------- URL ----------

function writeHash() {
  const ms = state.timeline.timeAt(state.i);
  const p = new URLSearchParams();
  p.set('t', new Date(ms).toISOString().slice(0, 16) + 'Z');
  if (state.timeline.kind === 'event') p.set('ev', state.timeline.id);
  if (state.sel) p.set('at', `${state.sel.lat.toFixed(4)},${state.sel.lon.toFixed(4)}`);
  p.set('f', String(state.frame));
  if (state.model !== 'v1') p.set('m', state.model);
  if (!state.fp) p.set('fp', '0');
  history.replaceState(null, '', `#${p.toString()}`);
}

function readHash() {
  const p = new URLSearchParams(location.hash.slice(1));
  const t = p.get('t');
  const ev = p.get('ev');
  if (ev) {
    state.timeline = { ...seasonTimeline, id: ev, kind: 'event' } as Timeline;
    if (t) pendingT = Date.parse(t);
  }
  if (t && !ev) {
    const i = seasonIndexOf(Date.parse(t));
    if (i >= 0 && i < seasonTimeline.steps) state.i = i;
  }
  const at = p.get('at');
  if (at) {
    const [la, lo] = at.split(',').map(Number);
    if (Number.isFinite(la) && Number.isFinite(lo)) state.sel = { lat: la, lon: lo, name: `${la.toFixed(3)} N, ${lo.toFixed(3)} E` };
  }
  const f = Number(p.get('f'));
  if (f === 0 || f === 30 || f === 60) state.frame = f;
  if (p.get('m') === 'p4h') state.model = 'p4h';
  if (p.get('fp') === '0') state.fp = false;
}

boot();
