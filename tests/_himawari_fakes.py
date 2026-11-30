"""Synthetic Himawari fixtures for the P4H H2 tests (no network): ISatSS tiles written with h5py at the real layout,
JMA HSD segments, and an in-memory S3 bucket served through a fake requests.Session (ListObjectsV2 XML + GET)."""
from __future__ import annotations

import bz2
import hashlib
import io
import struct
from datetime import datetime, timedelta, timezone
from urllib.parse import unquote

import h5py
import numpy as np

# real header values (reports/p4h/h0b_nc_header.json)
XS, XO = 55.88799029559623, -153719.91730803743
GEOM = (XS, XO, -XS, -XO, 140.7, 35785831.0, 6378137.0, 6356752.31414, "y")
SO = {"C13": (0.064208984375, 69.0), "C08": (0.12353515625, 69.0)}
OFFS = {"T016": (1100, 550), "T017": (1100, 1100), "T026": (1650, 550), "T027": (1650, 1100)}
BITS = {"C13": "B12", "C08": "B11"}
H_PL, C_L, K_B = 6.62606957e-34, 2.99792458e8, 1.3806488e-23
WL = {13: 10.41, 8: 6.24}


def bt_field(rows, cols, band: str = "C13"):
    """Smooth but pixel-distinct BT field (K) on global 0-based rows / cols."""
    r, c = np.asarray(rows, "float64"), np.asarray(cols, "float64")
    base = 250.0 if band == "C13" else 230.0
    return base + 25.0 * np.sin(r / 2.7) + 20.0 * np.cos(c / 3.1)


def tile_bytes(ch: str, tile: str, size: int = 550, raw: np.ndarray | None = None, offsets=None, geom=GEOM,
               channel_id: int | None = None, unsigned: bool = False, so=None) -> bytes:
    ro, co = offsets or OFFS[tile]
    sf, ao = so or SO[ch]
    if raw is None:
        rr, cc = np.meshgrid(np.arange(ro, ro + size), np.arange(co, co + size), indexing="ij")
        raw = np.round((bt_field(rr, cc, ch) - ao) / sf).astype("int16")
    bio = io.BytesIO()
    with h5py.File(bio, "w") as h:
        h.attrs["tile_row_offset"] = np.array([ro], "int32")
        h.attrs["tile_column_offset"] = np.array([co], "int32")
        h.attrs["channel_id"] = np.array([channel_id if channel_id is not None else int(ch[1:])], "int32")
        d = h.create_dataset("Sectorized_CMI", data=raw.astype("int16"), compression="gzip", compression_opts=1)
        d.attrs["scale_factor"] = np.array([sf], "float32")
        d.attrs["add_offset"] = np.array([ao], "float32")
        if unsigned:
            d.attrs["_Unsigned"] = np.bytes_("true")
        x = h.create_dataset("x", data=np.arange(co, co + raw.shape[1], dtype="int16"))
        x.attrs["scale_factor"], x.attrs["add_offset"] = np.array([geom[0]]), np.array([geom[1]])
        y = h.create_dataset("y", data=np.arange(ro, ro + raw.shape[0], dtype="int16"))
        y.attrs["scale_factor"], y.attrs["add_offset"] = np.array([geom[2]]), np.array([geom[3]])
        p = h.create_dataset("fixedgrid_projection", data=np.int32(-2147483647))
        p.attrs["grid_mapping_name"] = np.bytes_("geostationary")
        p.attrs["longitude_of_projection_origin"] = np.array([geom[4]])
        p.attrs["perspective_point_height"] = np.array([geom[5]])
        p.attrs["semi_major"] = np.array([geom[6]])
        p.attrs["semi_minor"] = np.array([geom[7]])
        p.attrs["sweep_angle_axis"] = np.bytes_(geom[8])
    return bio.getvalue()


# ------------------------------------------------------------------------------------------------- HSD
def planck_rad(tb, wl_um):
    lam = wl_um * 1e-6
    rad_m = 2 * H_PL * C_L ** 2 / (lam ** 5 * (np.exp(H_PL * C_L / (K_B * lam * np.asarray(tb, "float64"))) - 1))
    return rad_m / 1e6


def hsd_segment(band: int, first_line: int, n_lines: int, n_cols: int, tb: np.ndarray | None = None,
                counts: np.ndarray | None = None, gain: float = -0.0003, const: float = 12.0, valid_bits: int = 16,
                err: int = 65535, out: int = 65534, compress: bool = True) -> bytes:
    """Synthetic HSD segment with blocks 1..7 at the offsets read by src/ingestion/himawari_hsd.parse;
    rad2tb c0 = 0, c1 = 1, c2 = 0 (Tb = Te). tb: Tb (K) [n_lines, n_cols] -> counts via inverse Planck."""
    if counts is None:
        rad = planck_rad(tb, WL[band])
        counts = np.clip(np.round((rad - const) / gain), 0, min(2 ** valid_bits, out) - 1).astype("<u2")
    b1 = bytearray(282)
    struct.pack_into("<BHHB", b1, 0, 1, 282, 11, 0)
    b1[6:22] = b"Himawari-9".ljust(16, b"\0")
    hdr_len = 282 + 50 + 127 + 139 + 147 + 259 + 47
    struct.pack_into("<Hdddii", b1, 44, 0, 60000.0, 60000.007, 60000.008, hdr_len, 2 * n_lines * n_cols)
    b2 = bytearray(50)
    struct.pack_into("<BHHHHB", b2, 0, 2, 50, 16, n_cols, n_lines, 0)
    b3 = bytearray(127)
    struct.pack_into("<BH", b3, 0, 3, 127)
    struct.pack_into("<dIIffddd", b3, 3, 140.7, 20466275, 20466275, 2750.5, 2750.5, 42164.0, 6378.137, 6356.7523)
    b4 = bytearray(139)
    struct.pack_into("<BH", b4, 0, 4, 139)
    b5 = bytearray(147)
    struct.pack_into("<BH", b5, 0, 5, 147)
    struct.pack_into("<HdHHHdd", b5, 3, band, WL[band], valid_bits, err, out, gain, const)
    struct.pack_into("<ddddddddd", b5, 35, 0.0, 1.0, 0.0, 0.0, 1.0, 0.0, C_L, H_PL, K_B)
    b6 = bytearray(259)
    struct.pack_into("<BH", b6, 0, 6, 259)
    b7 = bytearray(47)
    struct.pack_into("<BHBBH", b7, 0, 7, 47, 10, (first_line - 1) // 550 + 1, first_line)
    raw = bytes(b1 + b2 + b3 + b4 + b5 + b6 + b7) + np.ascontiguousarray(counts, "<u2").tobytes()
    return bz2.compress(raw) if compress else raw


def fldk_segments_from_field(band_ch: str, shift=(0, 0), n_cols: int = 1300) -> dict[int, bytes]:
    """Segments S03 / S04 whose line L, column C (1-based) hold bt_field(L - 1 - dr, C - 1 - dc): ISatSS (r, c)
    matches FLDK (r + 1 + dr, c + 1 + dc), i.e. the cross-check must find shift (dr, dc)."""
    dr, dc = shift
    band = 13 if band_ch == "C13" else 8
    out = {}
    for seg in (3, 4):
        first = (seg - 1) * 550 + 1
        L = np.arange(first, first + 550)
        C = np.arange(1, n_cols + 1)
        LL, CC = np.meshgrid(L, C, indexing="ij")
        out[seg] = hsd_segment(band, first, 550, n_cols, tb=bt_field(LL - 1 - dr, CC - 1 - dc, band_ch))
    return out


# ------------------------------------------------------------------------------------------------- fake S3
class Resp:
    def __init__(self, status: int, content: bytes):
        self.status_code, self.content = status, content


class FakeBucket:
    """In-memory bucket: objects {key: (bytes, last_modified datetime)}; serves ListObjectsV2 (prefix, delimiter,
    continuation, page size `page`) and GET. `fail` = list of statuses returned by the next requests (then 200)."""

    def __init__(self, page: int = 1000):
        self.objects: dict[str, tuple[bytes, datetime]] = {}
        self.page, self.fail, self.calls = page, [], []

    def put(self, key: str, data: bytes, lm: datetime) -> None:
        self.objects[key] = (data, lm)

    def get(self, url: str, params=None, timeout=None):
        self.calls.append((url, dict(params or {})))
        if self.fail:
            st = self.fail.pop(0)
            if st == "exc":
                raise ConnectionError("synthetic")
            return Resp(st, b"err")
        path = url.split(".amazonaws.com", 1)[1]
        if path in ("/", ""):
            return Resp(200, self._list(params))
        key = unquote(path[1:])
        if key not in self.objects:
            return Resp(404, b"NoSuchKey")
        return Resp(200, self.objects[key][0])

    def _list(self, p: dict) -> bytes:
        pre, dl, tok = p.get("prefix", ""), p.get("delimiter"), p.get("continuation-token")
        keys = sorted(k for k in self.objects if k.startswith(pre))
        items = []
        seen = set()
        for k in keys:
            rest = k[len(pre):]
            if dl and dl in rest:
                cp = pre + rest.split(dl, 1)[0] + dl
                if cp not in seen:
                    seen.add(cp)
                    items.append(("P", cp))
            else:
                items.append(("K", k))
        start = int(tok) if tok else 0
        chunk = items[start:start + self.page]
        trunc = start + self.page < len(items)
        ns = "http://s3.amazonaws.com/doc/2006-03-01/"
        x = [f'<?xml version="1.0" encoding="UTF-8"?><ListBucketResult xmlns="{ns}"><Prefix>{pre}</Prefix>',
             f"<IsTruncated>{'true' if trunc else 'false'}</IsTruncated>"]
        if trunc:
            x.append(f"<NextContinuationToken>{start + self.page}</NextContinuationToken>")
        for kind, v in chunk:
            if kind == "P":
                x.append(f"<CommonPrefixes><Prefix>{v}</Prefix></CommonPrefixes>")
            else:
                data, lm = self.objects[v]
                x.append(f"<Contents><Key>{v}</Key><LastModified>{lm:%Y-%m-%dT%H:%M:%S}.000Z</LastModified>"
                         f"<ETag>&quot;{hashlib.md5(data).hexdigest()}&quot;</ETag><Size>{len(data)}</Size>"
                         "</Contents>")
        x.append("</ListBucketResult>")
        return "".join(x).encode()


def isat_key(kt: datetime, ch: str, tile: str) -> str:
    doy = kt.timetuple().tm_yday
    s = f"{kt:%Y}{doy:03d}{kt:%H%M%S}0"
    c = f"{kt:%Y}{doy:03d}{(kt + timedelta(minutes=8)):%H%M%S}0"
    return (f"AHI-L2-FLDK-ISatSS/{kt:%Y/%m/%d/%H%M}/OR_HFD-020-{BITS[ch]}-M1{ch}-{tile}_GH9_s{s}_c{c}.nc")


_TILE_CACHE: dict = {}


def add_scan(b: FakeBucket, kt: datetime, latency_min: float = 13.0, skip: tuple | None = None,
             late: dict | None = None, extra_folder_noise: bool = True) -> None:
    """8 objects (C13 / C08 x 4 tiles) of a scan; skip=(ch, tile) leaves one out; late={(ch, tile): minutes}."""
    for ch in ("C13", "C08"):
        for t in OFFS:
            if skip == (ch, t):
                continue
            if (ch, t) not in _TILE_CACHE:
                _TILE_CACHE[(ch, t)] = tile_bytes(ch, t)
            lat = (late or {}).get((ch, t), latency_min)
            b.put(isat_key(kt, ch, t), _TILE_CACHE[(ch, t)], kt + timedelta(minutes=lat))
    if extra_folder_noise:      # other channel / tile in the folder: must be ignored
        b.put(isat_key(kt, "C13", "T001").replace("C13", "C13"), b"x", kt + timedelta(minutes=12))


def utc(s: str) -> datetime:
    return datetime.fromisoformat(s).replace(tzinfo=timezone.utc)
