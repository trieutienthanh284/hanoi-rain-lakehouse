import maplibregl, { type GeoJSONSource, type ImageSource, type MapMouseEvent } from 'maplibre-gl';
import 'maplibre-gl/dist/maplibre-gl.css';
import './style.css';
import { circlePolygon, circleStat, circleWeights, type CellWeight, type CircleStat } from './circle';
import { cellBounds } from './grid';
import { BINS, fieldSize, renderField, type FieldExtent } from './field';
import {
  DayStore,
  FRAMES,
  buildWards,
  eventTimeline,
  filterNews,
  formatLocal,
  httpFetcher,
  localParts,
  polygonsOf,
  probCol,
  reasonKey,
  searchWards,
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
} from './data';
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

const FALLBACK_STYLE: maplibregl.StyleSpecification = {
  version: 8,
  sources: {},
  layers: [{ id: 'bg', type: 'background', paint: { 'background-color': '#f1f5f9' } }],
};

/** Style OpenFreeMap positron; nếu không tải được thì nền trơn để lớp mưa vẫn hiện. */
async function loadStyle(): Promise<string | maplibregl.StyleSpecification> {
  try {
    const ctl = new AbortController();
    const to = setTimeout(() => ctl.abort(), 8000);
    const r = await fetch(STYLE_URL, { signal: ctl.signal });
    clearTimeout(to);
    if (!r.ok) throw new Error(String(r.status));
    return (await r.json()) as maplibregl.StyleSpecification;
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
    attributionControl: { compact: true, customAttribution: T.BASEMAP_ATTRIBUTION },
  });
  map.addControl(new maplibregl.NavigationControl({ showCompass: false }), 'top-right');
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
      { id: 'field', type: 'raster', source: 'field', paint: { 'raster-opacity': 0.62, 'raster-fade-duration': 0, 'raster-resampling': 'linear' } },
      firstSymbol,
    );
    map.addSource('mask', {
      type: 'geojson',
      data: { type: 'Feature', properties: {}, geometry: { type: 'Polygon', coordinates: [world, ...holes] } },
    });
    map.addLayer({ id: 'mask', type: 'fill', source: 'mask', paint: { 'fill-color': '#e5e7eb', 'fill-opacity': 0.62 } }, firstSymbol);
    map.addSource('wards', { type: 'geojson', data: wardFc as unknown as GeoJSON.FeatureCollection });
    map.addLayer({
      id: 'wards-line',
      type: 'line',
      source: 'wards',
      minzoom: 10.5,
      paint: { 'line-color': '#64748b', 'line-width': 0.5, 'line-opacity': 0.5 },
    });
    map.addSource('boundary', { type: 'geojson', data: { type: 'FeatureCollection', features: boundary } as unknown as GeoJSON.FeatureCollection });
    map.addLayer({ id: 'boundary', type: 'line', source: 'boundary', paint: { 'line-color': '#1e3a8a', 'line-width': 1.6 } });
    map.addSource('circle', { type: 'geojson', data: emptyFc() });
    map.addLayer({ id: 'circle-fill', type: 'fill', source: 'circle', paint: { 'fill-color': '#0f172a', 'fill-opacity': 0.05 } });
    map.addLayer({
      id: 'circle-line',
      type: 'line',
      source: 'circle',
      paint: { 'line-color': '#0f172a', 'line-width': 2, 'line-dasharray': [2, 1.5] },
    });
    map.addSource('maxcell', { type: 'geojson', data: emptyFc() });
    map.addLayer({ id: 'maxcell', type: 'line', source: 'maxcell', paint: { 'line-color': '#dc2626', 'line-width': 1.5 } });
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
    map.addSource('center', { type: 'geojson', data: emptyFc() });
    map.addLayer({
      id: 'center',
      type: 'circle',
      source: 'center',
      paint: { 'circle-radius': 5, 'circle-color': '#0f172a', 'circle-stroke-color': '#fff', 'circle-stroke-width': 2 },
    });
    mapReady = true;
    if (state.sel) map.jumpTo({ center: [state.sel.lon, state.sel.lat] });
    update();
  });
  map.on('click', (e: MapMouseEvent) => {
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
    return;
  }
  const ring = circlePolygon(sel.lat, sel.lon, state.r).map(([la, lo]) => [lo, la]);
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
  const [cur, n30, n60] = await Promise.all([framesAt(ms), framesAt(ms + 30 * 60000), framesAt(ms + 60 * 60000)]);
  if (seq !== renderSeq) return;
  showStatus(cur ? null : 'Không có dữ liệu ở mốc này.');
  store.prefetch(tl.neighbours(state.i));
  drawField(cur?.f ?? null, cur?.slot ?? -1);
  drawIcons(cur?.f ?? null, cur?.slot ?? -1);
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
    <div class="bn-main">
      <strong class="bn-title">${esc(T.TITLE)}</strong>
      <span class="bn-product">— ${esc(T.PRODUCT)}</span>
      <button id="bn-toggle" class="link" aria-expanded="false">Lưu ý dữ liệu</button>
    </div>
    <div id="bn-more" hidden>
      <p>${esc(manifest.banner.vi)}</p>
      <ul>${notes}</ul>
    </div>`;
  $('bn-toggle').onclick = () => {
    state.bannerOpen = !state.bannerOpen;
    $('bn-more').hidden = !state.bannerOpen;
    $('bn-toggle').setAttribute('aria-expanded', String(state.bannerOpen));
  };
}

function renderStatic() {
  // ô tìm phường/xã
  $('search').innerHTML = `
    <label for="q" class="sr">Tìm phường/xã</label>
    <input id="q" type="search" autocomplete="off" placeholder="Tìm phường/xã (gõ không dấu được)" />
    <ul id="q-res" role="listbox" hidden></ul>`;
  const q = $<HTMLInputElement>('q');
  const res = $('q-res');
  let hits: Ward[] = [];
  const pick = (w: Ward) => {
    q.value = w.name;
    res.hidden = true;
    select({ lat: w.lat, lon: w.lon, name: w.name }, true);
  };
  q.oninput = () => {
    hits = searchWards(wards, q.value);
    res.innerHTML = hits.length
      ? hits.map((w, k) => `<li role="option" data-k="${k}">${esc(w.name)}</li>`).join('')
      : '<li class="muted">Không tìm thấy phường/xã (tên theo ranh giới hiện hành)</li>';
    res.hidden = q.value.trim() === '';
  };
  q.onkeydown = (e) => {
    if (e.key === 'Enter' && hits[0]) pick(hits[0]);
    if (e.key === 'Escape') res.hidden = true;
  };
  res.onclick = (e) => {
    const k = (e.target as HTMLElement).dataset.k;
    if (k !== undefined) pick(hits[Number(k)]);
  };
  $('drawer-handle').onclick = () => $('panel').classList.toggle('open');
}

let controlsKey = '';
function renderControls() {
  const key = `${state.frame}|${state.thr}|${state.compare}|${state.r}`;
  if (key === controlsKey) return;
  controlsKey = key;
  const chips = FRAMES.map(
    (L, k) => `<button class="chip ${state.frame === L ? 'on' : ''}" data-frame="${L}" aria-pressed="${state.frame === L}">${T.FRAME_LABELS[k]}</button>`,
  ).join('');
  $('mapctl').innerHTML = `
    <div class="row chips" role="group" aria-label="Khung dự báo">${chips}</div>
    <div class="row" role="group" aria-label="Ngưỡng">
      <button class="chip ${state.thr === '2p5' ? 'on' : ''}" data-thr="2p5">${T.LIGHT_LABEL}</button>
      <button class="chip ${state.thr === '7p6' ? 'on' : ''}" data-thr="7p6">${T.HEAVY_LABEL}</button>
    </div>
    <label class="row tog"><input type="checkbox" id="cmp" ${state.compare ? 'checked' : ''}/> So với thực tế (IMERG, hậu kiểm)</label>
    <label class="row rad">Bán kính <input id="rad" type="range" min="1" max="5" step="0.5" value="${state.r}"/> <b>${String(state.r).replace('.', ',')} km</b></label>`;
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
  $<HTMLInputElement>('rad').onchange = (e) => {
    state.r = Number((e.target as HTMLInputElement).value);
    updateWeights();
    update();
  };
}

let legendKey = '';
function renderLegend() {
  const key = `${state.frame}|${state.thr}|${state.compare}|${state.model}`;
  if (key === legendKey) return;
  legendKey = key;
  const model = state.model === 'v1' ? 'v1 (chính thức)' : 'p4h (ứng viên)';
  const thr = state.thr === '2p5' ? T.LIGHT_LABEL : T.HEAVY_LABEL;
  const rows = BINS.map((b) => `<li><i style="background:rgb(${b.color.join(',')})"></i>${b.label}</li>`).join('');
  $('legend').innerHTML = `
    <div class="lg-title">Xác suất mưa ${esc(thr)}</div>
    <div class="lg-sub">${esc(model)} · ${T.FRAME_LABELS[FRAMES.indexOf(state.frame)]}</div>
    <ul class="bins">${rows}</ul>
    ${state.thr === '7p6' ? `<div class="warn">${esc(T.HEAVY_NOTE)}</div>` : ''}
    <ul class="icons">
      <li><span class="ic gc">!</span> Icon GC (vận hành)</li>
      ${state.compare ? '<li><span class="ic im">!</span> Icon IMERG (hậu kiểm)</li>' : ''}
    </ul>
    <div class="lg-note">Icon: ${esc(T.ICON_NOTE)}.</div>`;
}

let clockKey = '';

/** Dựng khung đồng hồ khi đổi dòng thời gian; các lần khác chỉ cập nhật chữ, thanh trượt, nút chạy. */
function renderClock() {
  const tl = state.timeline;
  const ms = tl.timeAt(state.i);
  if (clockKey === tl.id) {
    $('ck-now').textContent = formatLocal(ms);
    const sl = $<HTMLInputElement>('ck-slider');
    if (document.activeElement !== sl) sl.value = String(state.i);
    const pb = $('ck-play');
    pb.textContent = state.playing ? '❚❚' : '▶';
    pb.setAttribute('aria-label', state.playing ? 'Tạm dừng' : 'Chạy');
    return;
  }
  clockKey = tl.id;
  const range =
    tl.kind === 'season' ? 'Replay 01/05–31/10/2025, bước 30 phút' : `Sự kiện: ${T.EVENT_LABELS[tl.id] ?? tl.id}`;
  const shortcuts: string[] = [];
  for (const ev of events) {
    if (ev.id === 'wettest3') {
      for (const d of ev.days_local)
        shortcuts.push(`<option value="day:${d}">${T.EVENT_LABELS.wettest3}: ${d.slice(8)}/${d.slice(5, 7)}/${d.slice(0, 4)}</option>`);
    } else shortcuts.push(`<option value="ev:${ev.id}">${esc(T.EVENT_LABELS[ev.id] ?? ev.id)}</option>`);
  }
  $('clock').innerHTML = `
    <div class="ck-time"><span id="ck-now">${esc(formatLocal(ms))}</span><small>${esc(range)}</small></div>
    <div class="ck-row">
      <button id="ck-prev" aria-label="Lùi 30 phút">◀</button>
      <button id="ck-play" aria-label="${state.playing ? 'Tạm dừng' : 'Chạy'}">${state.playing ? '❚❚' : '▶'}</button>
      <button id="ck-next" aria-label="Tiến 30 phút">▶▶</button>
      <input id="ck-slider" type="range" min="0" max="${tl.steps - 1}" value="${state.i}" aria-label="Thời điểm" />
    </div>
    <div class="ck-row">
      <select id="ck-ev" aria-label="Lối tắt đợt mưa">
        <option value="">Lối tắt đợt mưa…</option>${shortcuts.join('')}
      </select>
      ${tl.kind === 'event' ? '<button id="ck-season" class="link">← Về mùa 2025</button>' : ''}
    </div>`;
  $('ck-prev').onclick = () => step(-1);
  $('ck-next').onclick = () => step(1);
  $('ck-play').onclick = () => togglePlay();
  const sl = $<HTMLInputElement>('ck-slider');
  sl.oninput = () => {
    $('ck-now').textContent = formatLocal(tl.timeAt(Number(sl.value)));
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
    ['news', 'Bản tin (U1)'],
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
  if (state.tab === 'area') body.innerHTML = areaHtml(area);
  else if (state.tab === 'news') body.innerHTML = newsHtml(area);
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

function statLine(s: CircleStat, fmt: (v: number | null) => string): string {
  if (s.mean === null) return '—';
  const dir = s.maxDir ? ` (${esc(s.maxDir)})` : '';
  return `<b>${fmt(s.mean)}</b> <span class="mx">cao nhất ${fmt(s.max)}${dir}</span>`;
}

function areaHtml(a: AreaStats | null): string {
  const sel = state.sel;
  if (!sel) return '<p class="muted">Bấm vào bản đồ hoặc tìm phường/xã để xem khu vực.</p>';
  const head = `<h2>${esc(sel.name)}</h2><p class="muted">Vòng tròn bán kính ${String(state.r).replace('.', ',')} km · mô hình ${state.model === 'v1' ? 'v1 (chính thức)' : 'p4h (ứng viên)'}</p>`;
  if (!a) return `${head}<p class="muted">Không có dữ liệu ở mốc này.</p>`;
  const rows = a.frames
    .map((fs, k) => {
      const why = fs.p25.mean === null ? `<div class="why">${esc(T.REASON_TEXT[fs.reason] ?? fs.reason)}</div>` : '';
      const partial =
        fs.p25.mean !== null && fs.p25.coverage < 0.99
          ? `<div class="why">${Math.round((1 - fs.p25.coverage) * 100)} % diện tích vòng tròn không có giá trị (${esc(T.REASON_TEXT[fs.reason] ?? fs.reason)})</div>`
          : '';
      const obs = state.compare
        ? `<div class="obs">Thực tế (IMERG) lúc ${esc(localParts(state.timeline.timeAt(state.i) + fs.frame * 60000).time)}: ${fs.observed ? statLine(fs.observed, (v) => (v === null ? '—' : `${v.toFixed(1).replace('.', ',')} mm/h`)) : '—'}</div>`
        : '';
      return `<div class="fr ${state.frame === fs.frame ? 'cur' : ''}">
        <div class="fr-h">${T.AREA_FRAME_LABELS[k]}</div>
        <div class="fr-b">
          <div>${T.LIGHT_LABEL}: ${statLine(fs.p25, pct)}</div>
          <div class="heavy">${T.HEAVY_LABEL}: ${statLine(fs.p76, pct)}${fs.heavyCells ? ` · mưa to (thử nghiệm) ở ${fs.heavyCells} ô` : ''}</div>
          ${why}${partial}${obs}
        </div></div>`;
    })
    .join('');
  const icons = `
    <div class="ic-box">
      <div><span class="ic gc">!</span> Icon GC (vận hành): <b>${esc(T.ICON_TEXT[a.gcIcon])}</b> · mưa 6 h ${statLine(a.a6h, (v) => mm(v))} · 24 h ${statLine(a.a24h, (v) => mm(v))}</div>
      ${
        state.compare
          ? `<div><span class="ic im">!</span> Icon IMERG (hậu kiểm): <b>${esc(T.ICON_TEXT[a.imIcon])}</b> · mưa 6 h ${statLine(a.a6hH, (v) => mm(v))} · 24 h ${statLine(a.a24hH, (v) => mm(v))}</div>`
          : ''
      }
      <p class="note">Icon là ${esc(T.ICON_NOTE)}.</p>
      <p class="note">${esc(T.ICON_GC_NOTE[0].toUpperCase() + T.ICON_GC_NOTE.slice(1))}.</p>
    </div>`;
  return `${head}<div class="frames">${rows}</div>${icons}
    <p class="note">${esc(T.CIRCLE_NOTE)}</p><p class="note">${esc(T.PROB_NOTE)}</p>`;
}

function newsHtml(a: AreaStats | null): string {
  const note = `<p class="note strong">${esc(T.NEWS_NOTE)}.</p>`;
  if (!state.sel || !a) return `${note}<p class="muted">Chọn một vị trí để xem tin trong vòng tròn.</p>`;
  const d = localParts(state.timeline.timeAt(state.i)).date;
  const list = filterNews(news, a.cells, d, 2);
  const head = `<h2>Bản tin quanh ${esc(state.sel.name)}</h2><p class="muted">Tin có ô mưa trong vòng ${String(state.r).replace('.', ',')} km, ngày ${d.slice(8)}/${d.slice(5, 7)}/${d.slice(0, 4)} ± 2 ngày · ${list.length} tin</p>`;
  if (!list.length) return `${note}${head}<p class="muted">Không có tin phù hợp. Không có tin không có nghĩa là không có mưa hay ngập.</p>`;
  const items = list
    .map((it) => {
      const bits = [
        it.rainfall_mm != null ? `mưa ${String(it.rainfall_mm).replace('.', ',')} mm` : '',
        it.rain_period_text && it.rain_period_text !== it.temporal_text ? esc(it.rain_period_text) : '',
        it.flood_depth_text ? `độ sâu: ${esc(it.flood_depth_text)}` : '',
      ].filter(Boolean);
      let host = '';
      try {
        host = new URL(it.source_uri).hostname;
      } catch {
        host = it.source_name;
      }
      return `<li class="news">
        <div class="nw-h"><span class="tag">${esc(T.EVENT_TYPE_TEXT[it.event_type] ?? it.event_type)}</span> <b>${esc(it.feature_name ?? it.location_text_verbatim ?? 'Hà Nội')}</b></div>
        <div>${esc(it.temporal_text ?? it.event_date_start ?? '')}${bits.length ? ' · ' + bits.join(' · ') : ''}</div>
        <div class="muted small">Nguồn: <a href="${esc(it.source_uri)}" target="_blank" rel="noopener noreferrer">${esc(it.source_name)}</a> (${esc(host)}) · độ tin cậy ${esc(it.confidence)} · ${esc(it.review_effective)}</div>
      </li>`;
    })
    .join('');
  return `${note}${head}<ul class="newslist">${items}</ul>`;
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
    </ul>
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
}

boot();
