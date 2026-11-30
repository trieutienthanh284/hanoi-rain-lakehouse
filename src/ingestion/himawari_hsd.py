"""P4H — minimal JMA Himawari Standard Data (HSD) reader (moved from reports/p4h/h0_hsd_parse.py, H0) and the H2 smoke
cross-check ISatSS vs AHI-L1b-FLDK (configs/model_p4h.yaml pre_registered.himawari_source.cross_check_smoke).

HSD: header blocks 1/2/3/5/7 (little endian), counts uint16 after the total header length;
counts -> radiance (gain * count + constant) -> effective Tb (Planck, block-5 constants) -> Tb = c0 + c1*Te + c2*Te^2.
Error / outside-scan counts, counts >= 2^valid_bits and radiance <= 0 -> NaN. stdlib + numpy only.

Cross-check: FLDK pixel (line L, column C, 1-based) vs ISatSS pixel (row r, column c, 0-based of the 5500 x 5500
2 km grid). Shift (dr, dc) compares ISatSS[r, c] with FLDK[L = r + 1 + dr, C = c + 1 + dc], dr, dc in {-1, 0, 1}.
Per scan and band: p99 |dBT| over the common valid domain pixels for each shift; best shift = smallest p99 (ties:
smaller |dr| + |dc|, then (dr, dc) order). Pass iff at the best shift p99 <= 0.5 K for every scan and band AND the best
shift is identical for all of them; else STOP (STOP_CROSSCHECK.json).
"""
from __future__ import annotations

import bz2
import struct

import numpy as np

SHIFTS = [(dr, dc) for dr in (-1, 0, 1) for dc in (-1, 0, 1)]
P99_MAX_K = 0.5
FLDK_PRODUCT = "AHI-L1b-FLDK"


def fldk_key(t, band: int, segment: int, res: str = "R20") -> str:
    """AHI-L1b-FLDK/YYYY/MM/DD/HHMM/HS_H09_YYYYMMDD_HHMM_Bnn_FLDK_Rrr_Sss10.DAT.bz2 (H0, reports/p4h/h0_probe.json)."""
    return (f"{FLDK_PRODUCT}/{t:%Y/%m/%d/%H%M}/HS_H09_{t:%Y%m%d_%H%M}_B{band:02d}_FLDK_{res}_"
            f"S{segment:02d}10.DAT.bz2")


def _u(fmt: str, b: bytes, o: int):
    return struct.unpack_from("<" + fmt, b, o)


def parse(data: bytes) -> tuple[dict, np.ndarray]:
    """One HSD segment file (bz2-compressed or plain bytes) -> (header dict, counts uint16 [lines, columns])."""
    raw = bz2.decompress(data) if data[:3] == b"BZh" else data
    no, ln, nblk, bo = _u("BHHB", raw, 0)
    sat = raw[6:22].split(b"\0")[0].decode(errors="replace")
    timeline, t_start, t_end, t_create, hdr_len, data_len = _u("Hdddii", raw, 44)
    b1 = dict(block_len=ln, n_header_blocks=nblk, byte_order=bo, satellite=sat, obs_start_mjd=t_start,
              obs_end_mjd=t_end, file_creation_mjd=t_create, total_header_len=hdr_len, total_data_len=data_len)
    o = ln
    no2, ln2, bpp, ncol, nline, comp = _u("BHHHHB", raw, o)
    b2 = dict(bits_per_pixel=bpp, n_columns=ncol, n_lines=nline, compression_flag=comp)
    o += ln2
    no3, ln3 = _u("BH", raw, o)
    sub_lon, cfac, lfac, coff, loff, dist, req, rpol = _u("dIIffddd", raw, o + 3)
    b3 = dict(sub_lon=sub_lon, CFAC=cfac, LFAC=lfac, COFF=coff, LOFF=loff, sat_distance_km=dist, r_eq_km=req,
              r_pol_km=rpol)
    o += ln3
    _, ln4 = _u("BH", raw, o)
    o += ln4
    no5, ln5 = _u("BH", raw, o)
    band, wl_um, valid_bits, cnt_err, cnt_out, gain, const = _u("HdHHHdd", raw, o + 3)
    b5 = dict(band=band, central_wavelength_um=wl_um, valid_bits=valid_bits, count_error=cnt_err,
              count_outside_scan=cnt_out, gain=gain, constant=const)
    if band >= 7:
        c0, c1, c2, C0, C1, C2, c_light, h_pl, k_b = _u("ddddddddd", raw, o + 35)
        b5.update(rad2tb_c0=c0, rad2tb_c1=c1, rad2tb_c2=c2, tb2rad_C0=C0, tb2rad_C1=C1, tb2rad_C2=C2,
                  speed_of_light=c_light, planck=h_pl, boltzmann=k_b)
    o += ln5
    _, ln6 = _u("BH", raw, o)
    o += ln6
    no7, ln7, nseg, seq, first_line = _u("BHBBH", raw, o)
    b7 = dict(total_segments=nseg, segment_seq=seq, first_line_number=first_line)
    if len(raw) < hdr_len + 2 * ncol * nline:
        raise ValueError(f"HSD data truncated: {len(raw)} < {hdr_len + 2 * ncol * nline}")
    counts = np.frombuffer(raw, dtype="<u2", count=ncol * nline, offset=hdr_len).reshape(nline, ncol)
    return dict(b1=b1, b2=b2, b3=b3, b5=b5, b7=b7), counts


def to_tb(counts: np.ndarray, b5: dict) -> np.ndarray:
    """Counts -> brightness temperature (K), IR bands (band >= 7)."""
    c = counts.astype("float64")
    bad = (counts == b5["count_error"]) | (counts == b5["count_outside_scan"]) | (counts >= 2 ** b5["valid_bits"])
    rad = b5["gain"] * c + b5["constant"]                          # W m-2 sr-1 um-1
    lam = b5["central_wavelength_um"] * 1e-6
    rad_m = rad * 1e6                                               # per metre
    h, cl, k = b5["planck"], b5["speed_of_light"], b5["boltzmann"]
    with np.errstate(invalid="ignore", divide="ignore"):
        te = (h * cl / (k * lam)) / np.log(1 + (2 * h * cl ** 2) / (lam ** 5 * rad_m))
    tb = b5["rad2tb_c0"] + b5["rad2tb_c1"] * te + b5["rad2tb_c2"] * te ** 2
    tb[bad | (rad <= 0)] = np.nan
    return tb


def fldk_window(segments: list[tuple[dict, np.ndarray]], lines: tuple[int, int], cols: tuple[int, int]) -> np.ndarray:
    """Tb over 1-based lines [l0, l1] x columns [c0, c1] assembled from parsed segments (NaN where not covered)."""
    (l0, l1), (c0, c1) = lines, cols
    out = np.full((l1 - l0 + 1, c1 - c0 + 1), np.nan)
    for meta, counts in segments:
        fl, nl = meta["b7"]["first_line_number"], meta["b2"]["n_lines"]
        a, b = max(l0, fl), min(l1, fl + nl - 1)
        if a > b:
            continue
        tb = to_tb(counts[a - fl:b - fl + 1, c0 - 1:c1], meta["b5"])
        out[a - l0:b - l0 + 1, :tb.shape[1]] = tb
    return out


def compare_shifts(isat_bt: np.ndarray, rows: tuple[int, int], cols: tuple[int, int], fldk_bt: np.ndarray,
                   mask: np.ndarray) -> dict:
    """isat_bt [H, W] over global 0-based rows/cols; fldk_bt over 1-based lines rows[0]..rows[1]+2 (i.e. r - 1 .. r + 1
    margin: lines rows[0] .. rows[1] + 2) and columns cols[0] .. cols[1] + 2; mask [H, W] = domain pixels.
    Returns p99 |dBT| and n per shift and the best shift."""
    H, W = isat_bt.shape
    res = {}
    for dr, dc in SHIFTS:
        # ISatSS r -> FLDK line r + 1 + dr; fldk_bt row index of line L is L - rows[0]
        f = fldk_bt[1 + dr:1 + dr + H, 1 + dc:1 + dc + W]
        d = np.abs(isat_bt.astype("float64") - f)
        v = d[mask & np.isfinite(d)]
        res[f"{dr},{dc}"] = {"p99": round(float(np.percentile(v, 99)), 4) if v.size else None,
                             "median": round(float(np.median(v)), 4) if v.size else None, "n": int(v.size)}
    cand = [(r["p99"], abs(int(k.split(",")[0])) + abs(int(k.split(",")[1])), SHIFTS.index(tuple(map(int,
             k.split(",")))), k) for k, r in res.items() if r["p99"] is not None]
    best = min(cand)[3] if cand else None
    return {"shifts": res, "best": best, "best_p99": res[best]["p99"] if best else None}


def crosscheck_verdict(results: list[dict]) -> dict:
    """results: one compare_shifts() dict per (scan, band), each with 'scan' and 'band'. Pre-registered rule."""
    bests = {r["best"] for r in results}
    worst = max((r["best_p99"] if r["best_p99"] is not None else float("inf")) for r in results) if results \
        else float("inf")
    ok = bool(results) and len(bests) == 1 and None not in bests and worst <= P99_MAX_K
    return {"pass": ok, "best_shift_dr_dc": sorted(bests, key=str)[0] if len(bests) == 1 else None,
            "best_shifts_seen": sorted(map(str, bests)), "max_best_p99_k": None if worst == float("inf") else worst,
            "p99_max_k": P99_MAX_K, "n_scan_band": len(results),
            "rule": "at the best shift p99 |dBT| <= 0.5 K for every scan and band AND one best shift for all"}
