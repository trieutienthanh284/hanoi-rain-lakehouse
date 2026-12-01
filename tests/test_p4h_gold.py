"""P4H H3.1 Gold Himawari side table on SYNTHETIC Silver (no network, no real data): scan rule at pt (lookback 60,
complete scans only, availability, age), H-b earlier scan (window +-5, its availability <= pt), outage, G2, row count,
hid identity, feature names, backfill gate refusals; protocol amendment 1 (D253): hash guard, unusable scans (> 30 min)
excluded everywhere, acceptance boundaries, gate truth table, manifest vs Silver equivalence."""
import copy
import json
from datetime import date

import numpy as np
import pandas as pd
import pytest

from src.gold import p4h_him as HG
from src.ingestion.himawari_isatss import STAT_COLUMNS
from src.models import p4h as P4H
from src.models import p4h_amend as PA
from src.realtime import common as C

CFG = P4H.load_cfg()
PIX = np.array([4041 * 3600 + 3843, 4042 * 3600 + 3843], "int64")
T = pd.Timestamp


def _silver(scans, n_objects=8, base=250.0):
    """scans: list of (key_time, available_time[, lastmod_max]); statistic value = base + minute index of the key time.
    lastmod_max defaults to available_time (available_time = max(key + 20, lastmod_max))."""
    rows = []
    for sc in scans:
        k, a = T(sc[0], tz="UTC"), T(sc[1], tz="UTC")
        lm = T(sc[2], tz="UTC") if len(sc) > 2 else a
        for p in PIX:
            r = {"pixel_id": p, "scan_key_time": k, "available_time": a, "lastmod_max": lm, "n_objects": n_objects}
            v = base + (k.hour * 60 + k.minute) / 10.0 + (p == PIX[1])
            for c in STAT_COLUMNS:
                r[c] = v
            rows.append(r)
    return pd.DataFrame(rows)


def _keys(t0s, frames=(0, 30, 60)):
    return pd.DataFrame([{"pixel_id": p, "t0": T(t, tz="UTC"), "lead_min": L} for t in t0s for p in PIX for L in frames])


def test_feature_names_exact_and_audit_not_features():
    g = HG.groups(CFG)
    assert [len(g[k]) for k in ("h_a", "h_b", "h_c")] == [16, 7, 4]
    names = HG.feature_names(CFG)
    assert len(names) == 27 == len(set(names)) and all(c.startswith("him_") for c in names)
    assert not set(HG.AUDIT) & set(names)
    assert HG.silver_map(CFG)["him_frac_lt220_n5x5"] == "frac_lt220_n5x5"
    assert names[:5] == ["him_b13_min", "him_b13_mean", "him_b13_p10", "him_frac_lt235", "him_frac_lt220"]


def test_scan_rule_lookback_availability_complete_and_age():
    # pt = 12:10. scan 12:00 available 12:20 (> pt) -> not usable; 11:50 complete, available 12:10 -> used, age 20
    s = pd.concat([_silver([("2024-07-15 11:50", "2024-07-15 12:10")]),
                   _silver([("2024-07-15 12:00", "2024-07-15 12:20")]),
                   _silver([("2024-07-15 11:40", "2024-07-15 12:00")], n_objects=7)])     # incomplete: never used
    out = HG.compute(_keys(["2024-07-15 12:00"]), s, CFG)
    assert len(out) == 6 and (out["him_age_min"] == 20).all()
    assert (out["him_scan_key_time"] == T("2024-07-15 11:50", tz="UTC")).all()
    assert (out["him_scan_avail"] <= T("2024-07-15 12:10", tz="UTC")).all()
    v0 = out[out["pixel_id"] == PIX[0]]["him_b13_min"]
    assert np.allclose(v0, 250 + (11 * 60 + 50) / 10)
    assert (out.groupby(["pixel_id", "t0"])["him_b13_min"].nunique() == 1).all()        # same for every frame
    # lookback: newest admissible scan older than pt - 60 min -> all NaN
    s2 = _silver([("2024-07-15 11:00", "2024-07-15 11:20")])
    o2 = HG.compute(_keys(["2024-07-15 12:00"]), s2, CFG)
    assert o2[HG.feature_names(CFG)].isna().all().all() and o2["him_scan_key_time"].isna().all()
    # exactly 60 min old (11:10 at pt 12:10) is admissible
    o3 = HG.compute(_keys(["2024-07-15 12:00"]), _silver([("2024-07-15 11:10", "2024-07-15 11:30")]), CFG)
    assert (o3["him_age_min"] == 60).all()


def test_hb_window_and_late_earlier_scan():
    scans = [("2024-07-15 11:50", "2024-07-15 12:10"), ("2024-07-15 11:40", "2024-07-15 12:00"),
             ("2024-07-15 11:30", "2024-07-15 11:50"), ("2024-07-15 11:20", "2024-07-15 11:40")]
    out = HG.compute(_keys(["2024-07-15 12:00"], (30,)), _silver(scans), CFG)
    r = out[out["pixel_id"] == PIX[0]].iloc[0]
    assert r["him_d_b13_min_10"] == pytest.approx(1.0) and r["him_d_b13_mean_20"] == pytest.approx(2.0)
    assert r["him_d_b13_min_30"] == pytest.approx(3.0) and r["him_d_frac_lt235_30"] == pytest.approx(3.0)
    assert r["him_prev_avail_max"] == T("2024-07-15 12:00", tz="UTC")
    # the earlier 10-min scan was uploaded late (available 12:15 > pt 12:10) -> D10 NaN, D20 / D30 kept
    late = [scans[0], ("2024-07-15 11:40", "2024-07-15 12:15"), scans[2], scans[3]]
    o2 = HG.compute(_keys(["2024-07-15 12:00"], (30,)), _silver(late), CFG)
    r2 = o2[o2["pixel_id"] == PIX[0]].iloc[0]
    assert np.isnan(r2["him_d_b13_min_10"]) and np.isnan(r2["him_d_b13_mean_10"])
    assert r2["him_d_b13_min_20"] == pytest.approx(2.0)
    assert r2["him_prev_avail_max"] <= T("2024-07-15 12:10", tz="UTC")
    # window +-5: an earlier scan 6 min off target is not used; one 5 min off is used; tie -> earlier key time
    key = np.array([T(x, tz="UTC").value for x in ("2024-07-15 11:34", "2024-07-15 11:45", "2024-07-15 11:50")])
    av = key + 20 * HG.NS_MIN
    pt = T("2024-07-15 12:10", tz="UTC").value
    assert HG.earlier_scan(2, pt, key, av, 10) == 1           # target 11:40, 11:45 is +5
    assert HG.earlier_scan(2, pt, key, av, 16) == 0           # target 11:34
    assert HG.earlier_scan(2, pt, key, av, 21) == 0           # target 11:29: 11:34 is +5 (bound inclusive)
    key2 = np.array([T(x, tz="UTC").value for x in ("2024-07-15 11:35", "2024-07-15 11:45", "2024-07-15 11:50")])
    assert HG.earlier_scan(2, pt, key2, key2 + 20 * HG.NS_MIN, 10) == 0   # 11:35 and 11:45 tie at 5 min -> earlier
    assert HG.earlier_scan(2, pt, key2, key2 + 20 * HG.NS_MIN, 21) == -1  # target 11:29: 11:35 is 6 min off


def test_outage_rows_are_nan():
    s = _silver([("2025-10-11 15:20", "2025-10-11 15:40"), ("2025-10-12 00:00", "2025-10-12 00:20")])
    out = HG.compute(_keys(["2025-10-11 15:30", "2025-10-12 00:10"]), s, CFG)
    a = out[out["t0"] == T("2025-10-11 15:30", tz="UTC")]
    b = out[out["t0"] == T("2025-10-12 00:10", tz="UTC")]
    assert a["him_b13_min"].notna().all()
    assert b[HG.feature_names(CFG)].isna().all().all() and b["him_scan_key_time"].isna().all()
    assert HG.outage_days(CFG) == (date(2025, 10, 12), date(2025, 10, 31))


def test_g2_row_count_duplicates_and_violation():
    out = HG.compute(_keys(["2024-07-15 12:00"]), _silver([("2024-07-15 11:50", "2024-07-15 12:10")]), CFG)
    g = HG.g2_check(out, 6, CFG)
    assert g["violations"] == 0 and g["g2_violations"] == 0
    assert HG.g2_check(out, 7, CFG)["row_count_diff"] == -1
    bad = out.copy()
    bad.loc[0, "him_scan_avail"] = T("2024-07-15 12:11", tz="UTC")
    bad.loc[1, "him_prev_avail_max"] = T("2024-07-15 12:30", tz="UTC")
    g2 = HG.g2_check(bad, 6, CFG)
    assert g2["scan_avail_gt_pt"] == 1 and g2["prev_avail_gt_pt"] == 1 and g2["g2_violations"] == 2
    dup = pd.concat([out, out.iloc[:1]], ignore_index=True)
    assert HG.g2_check(dup, 7, CFG)["duplicate_keys"] == 1
    nan = HG.nan_share(out, CFG)
    assert set(nan) == set(HG.feature_names(CFG)) and nan["him_b13_min"] == 0.0


def test_rows_equal_keys_and_pt_rule():
    k = _keys(["2024-07-15 12:00", "2024-07-15 12:30"])
    out = HG.compute(k, pd.DataFrame(), CFG)                     # no Silver at all: rows kept, all NaN
    assert len(out) == len(k) and out[HG.feature_names(CFG)].isna().all().all()
    assert list(out.columns) == HG.KEYS + HG.feature_names(CFG) + HG.AUDIT
    g = k.copy()
    g["prediction_time"] = g["t0"] + pd.Timedelta(minutes=10)
    HG.assert_pt(g)
    g.loc[0, "prediction_time"] += pd.Timedelta(minutes=1)
    with pytest.raises(RuntimeError, match="prediction_time"):
        HG.assert_pt(g)


def test_hid_changes_with_inputs(tmp_path, monkeypatch):
    A = PA.AMENDMENT_SHA
    a = HG.gold_him_id("9a3d4e3b1cb9", P4H.PREREG_SHA_P4H, "a4a6329bcf13", A)
    assert len(a) == 12 and a == HG.gold_him_id("9a3d4e3b1cb9", P4H.PREREG_SHA_P4H, "a4a6329bcf13", A)
    assert a != HG.gold_him_id("000000000000", P4H.PREREG_SHA_P4H, "a4a6329bcf13", A)
    assert a != HG.gold_him_id("9a3d4e3b1cb9", "x" * 64, "a4a6329bcf13", A)
    assert a != HG.gold_him_id("9a3d4e3b1cb9", P4H.PREREG_SHA_P4H, "b" * 12, A)
    assert a != HG.gold_him_id("9a3d4e3b1cb9", P4H.PREREG_SHA_P4H, "a4a6329bcf13", "0" * 64)   # hid has the amendment
    f = tmp_path / "src" / "gold" / "p4h_him.py"
    f.parent.mkdir(parents=True)
    f.write_bytes((HG.CODE_ROOT / "src/gold/p4h_him.py").read_bytes() + b"\n# changed\n")
    monkeypatch.setattr(HG, "CODE_ROOT", tmp_path)
    assert a != HG.gold_him_id("9a3d4e3b1cb9", P4H.PREREG_SHA_P4H, "a4a6329bcf13", A)
    assert HG.part_key(a, 2024, 7) == f"lake/v1/gold/met_training/table_v4_him/hid={a}/month=2024-07/part.parquet"


RUN = "lake/v1/runs/himawari_backfill/3029cbd7c290/"
SIL = "lake/v1/silver/himawari/sid=9a3d4e3b1cb9/"


def _store(tmp_path, done=None, stop=None, skip_day=None):
    st = C.open_store(f"local:{tmp_path}", {"remote": {"realtime_prefix": "lake/v1/", "status_prefix": "lake/v1/",
                                                       "bucket_env": "R2_BUCKET"}})
    st.allowed = ("lake/v1/",)
    if done is not None:
        st.put(RUN + "done.json", json.dumps(done).encode())
    if stop:
        st.put(RUN + stop, b"{}")
    for d in HG.active_days(CFG):
        if d != skip_day:
            st.put(f"{SIL}date={d}/dq.json", b"{}")
    return st


def test_backfill_gate_refusals(tmp_path):
    ok = {"latency_pass": True, "sid": "9a3d4e3b1cb9"}
    days = HG.active_days(CFG)
    assert len(days) == 184 + 153 + 11 and days[-1] == "2025-10-11" and "2025-10-12" not in days
    good, rec = HG.backfill_gate(_store(tmp_path / "a", ok), RUN, SIL, "9a3d4e3b1cb9", CFG)
    assert good and rec["reason"] == "ok"
    cases = [(None, None, None, "done.json missing"), ({**ok, "latency_pass": False}, None, None, "latency_pass"),
             ({**ok, "sid": "ffffffffffff"}, None, None, "sid"), (ok, "STOP_LATENCY.json", None, "STOP"),
             (ok, "STOP_HTTP-p1of6.json", None, "STOP"), (ok, None, "2025-07-04", "without dq.json")]
    for k, (d, stop, skip, why) in enumerate(cases):
        g, r = HG.backfill_gate(_store(tmp_path / f"c{k}", d, stop, skip), RUN, SIL, "9a3d4e3b1cb9", CFG)
        assert not g and why in r["reason"], (k, r["reason"])


# ============================================================================ protocol amendment 1 (D253)
def test_amendment_hash_guard(tmp_path):
    import yaml
    a = PA.load_amendment()
    assert a["id"] == 1 and a["pre_registered_sha"] == P4H.PREREG_SHA_P4H and PA.file_sha() == PA.AMENDMENT_SHA
    raw = yaml.safe_load(PA.AMEND_PATH.read_text(encoding="utf-8"))
    # same method as p4fg.prereg_sha, applied to the amendment block
    import hashlib
    assert PA.amendment_sha(raw) == hashlib.sha256(json.dumps(raw["amendment"], sort_keys=True).encode()).hexdigest()
    assert raw["amendment"]["h_b_reading"]["pre_registered_text"] == \
        CFG["pre_registered"]["features"]["definitions"]["earlier_scan"]          # quoted verbatim
    for mut in (lambda r: r["amendment"]["rule"].__setitem__("latency_max_min", 31),
                lambda r: r["amendment"]["acceptance"].__setitem__("share_over_20_min_max", 0.02),
                lambda r: r["amendment"].__setitem__("statement", "x")):
        r = copy.deepcopy(raw)
        mut(r)
        p = tmp_path / "a.yaml"
        p.write_text(yaml.safe_dump(r), encoding="utf-8")
        assert PA.file_sha(p) not in (None, PA.AMENDMENT_SHA)
        with pytest.raises(RuntimeError, match="stop and ask"):
            PA.load_amendment(p)
    assert PA.file_sha(tmp_path / "missing.yaml") is None


def _manifest(scans):
    """scans: list of (key_time, [8 latencies in minutes]) -> manifest rows (used objects)."""
    rows = []
    for k, lats in scans:
        k = T(k, tz="UTC")
        for j, x in enumerate(lats):
            rows.append({"scan_key_time": k, "channel": "C13" if j < 4 else "C08", "tile": f"T{j % 4}",
                         "last_modified": k + pd.Timedelta(minutes=x), "used": True})
    rows.append({"scan_key_time": T("2024-07-15 00:00", tz="UTC"), "channel": "C13", "tile": "T9",
                 "last_modified": T("2024-07-15 09:00", tz="UTC"), "used": False})   # unused rows are ignored
    return pd.DataFrame(rows)


def test_exclusion_31_min_object_and_30_min_kept():
    man = _manifest([("2024-07-15 11:30", [18] * 7 + [31]), ("2024-07-15 11:40", [19] * 7 + [30.0]),
                     ("2024-07-15 11:50", [20] * 8)])
    bad = PA.unusable_from_manifest(man)
    assert list(bad) == [T("2024-07-15 11:30", tz="UTC").value]                 # 31 out, 30.0 exactly kept
    # the same scans in Silver: lastmod_max = latest object; available_time = max(key + 20, lastmod_max)
    s = _silver([("2024-07-15 11:30", "2024-07-15 12:01", "2024-07-15 12:01"),
                 ("2024-07-15 11:40", "2024-07-15 12:10", "2024-07-15 12:10"),
                 ("2024-07-15 11:50", "2024-07-15 12:10", "2024-07-15 12:10")])
    assert list(HG.unusable_keys(s)) == list(bad)
    assert len(HG.scan_table(s)) == 2                                          # never counted as complete
    f, b2 = HG.exclude_unusable(s)
    assert len(f) == 2 * len(PIX) and list(b2) == list(bad)
    # 30 min + 1 microsecond is late
    s2 = _silver([("2024-07-15 11:40", "2024-07-15 12:10:00.000001", "2024-07-15 12:10:00.000001")])
    assert HG.unusable_keys(s2).size == 1
    with pytest.raises(RuntimeError, match="lastmod_max"):
        HG.compute(_keys(["2024-07-15 12:00"]), s.drop(columns="lastmod_max"), CFG)


def test_unusable_scan_never_current_nor_earlier():
    # pt 12:10. 11:30 has an object 31 min late (available 12:01 <= pt): without the amendment it would be the used scan
    s = _silver([("2024-07-15 11:30", "2024-07-15 12:01", "2024-07-15 12:01"),
                 ("2024-07-15 11:20", "2024-07-15 11:40"), ("2024-07-15 11:10", "2024-07-15 11:30"),
                 ("2024-07-15 11:00", "2024-07-15 11:20"), ("2024-07-15 10:50", "2024-07-15 11:10")])
    out = HG.compute(_keys(["2024-07-15 12:00"], (30,)), s, CFG)
    assert (out["him_scan_key_time"] == T("2024-07-15 11:20", tz="UTC")).all() and (out["him_age_min"] == 50).all()
    assert HG.g2_check(out, len(out), CFG)["violations"] == 0
    # as the earlier scan: used 11:40 (available 12:00), D10 target 11:30 = the late scan (available 12:01 <= pt) -> NaN
    s2 = _silver([("2024-07-15 11:40", "2024-07-15 12:00"), ("2024-07-15 11:30", "2024-07-15 12:01", "2024-07-15 12:01"),
                  ("2024-07-15 11:20", "2024-07-15 11:40"), ("2024-07-15 11:10", "2024-07-15 11:30")])
    r = HG.compute(_keys(["2024-07-15 12:00"], (30,)), s2, CFG)
    r = r[r["pixel_id"] == PIX[0]].iloc[0]
    assert r["him_scan_key_time"] == T("2024-07-15 11:40", tz="UTC")
    assert np.isnan(r["him_d_b13_min_10"]) and r["him_d_b13_min_20"] == pytest.approx(2.0)
    assert r["him_d_b13_mean_30"] == pytest.approx(3.0)
    # control: without the late object (lastmod 11:59) the same scan is the D10 earlier scan
    s3 = _silver([("2024-07-15 11:40", "2024-07-15 12:00"), ("2024-07-15 11:30", "2024-07-15 11:59", "2024-07-15 11:59"),
                  ("2024-07-15 11:20", "2024-07-15 11:40"), ("2024-07-15 11:10", "2024-07-15 11:30")])
    r3 = HG.compute(_keys(["2024-07-15 12:00"], (30,)), s3, CFG)
    assert r3.iloc[0]["him_d_b13_min_10"] == pytest.approx(1.0)


def test_hb_reading_nearest_first_no_substitution():
    """Operational reading (amendment h_b_reading): nearest USABLE window scan first; if it is available after pt ->
    NaN even if another window scan is available (no substitution). Off-grid keys (never seen on the real 10-min grid,
    reports/p4h/h3b_amend_check.json: 0 windows with > 1 scan)."""
    s = _silver([("2024-07-15 11:50", "2024-07-15 12:10"),
                 ("2024-07-15 11:41", "2024-07-15 12:11", "2024-07-15 12:11"),     # nearest (+1), 30.0 min: usable,
                 ("2024-07-15 11:36", "2024-07-15 11:56")])                         # but after pt; -4 min available
    r = HG.compute(_keys(["2024-07-15 12:00"], (30,)), s, CFG).iloc[0]
    assert np.isnan(r["him_d_b13_min_10"]) and np.isnan(r["him_d_b13_mean_10"])
    # the nearest scan made unusable (31 min) no longer exists -> the -4 min scan is the earlier scan
    s2 = _silver([("2024-07-15 11:50", "2024-07-15 12:10"),
                  ("2024-07-15 11:41", "2024-07-15 12:12", "2024-07-15 12:12"),
                  ("2024-07-15 11:36", "2024-07-15 11:56")])
    r2 = HG.compute(_keys(["2024-07-15 12:00"], (30,)), s2, CFG)
    r2 = r2[r2["pixel_id"] == PIX[0]].iloc[0]
    assert r2["him_d_b13_min_10"] == pytest.approx((11 * 60 + 50 - 11 * 60 - 36) / 10)


def test_acceptance_boundaries():
    # 100 used objects in usable scans: 1 % > 20 min -> pass; 2 % -> fail; a > 30 object in an unusable scan is dropped
    ok = _manifest([(f"2024-07-15 {10 + j // 6:02d}:{(j % 6) * 10:02d}", [21] + [10] * 7 if j == 0 else [10] * 8)
                    for j in range(12)] + [("2024-07-15 23:00", [10] * 3 + [10] + [10] * 3 + [10])])
    ok = ok[ok["used"]].iloc[:100]
    a = PA.acceptance(ok)
    assert a["n_objects_usable"] == 100 and a["n_over_20"] == 1 and a["share_over_20"] == 0.01 and a["pass"]
    two = ok.copy()
    two.loc[two.index[8], "last_modified"] = two.loc[two.index[8], "scan_key_time"] + pd.Timedelta(minutes=25)
    assert not PA.acceptance(two)["pass"] and PA.acceptance(two)["share_over_20"] == 0.02
    late = pd.concat([ok, _manifest([("2024-07-16 01:00", [10] * 7 + [376.57])])])
    al = PA.acceptance(late)
    assert al["pass"] and al["n_unusable_scans"] == 1 and al["n_objects_excluded"] == 8 and al["n_over_30"] == 0
    edge = _manifest([("2024-07-16 02:00", [30.0] * 8)])
    assert PA.acceptance(edge)["n_over_30"] == 0 and PA.acceptance(edge)["n_over_20"] == 8   # 30.0 kept, > 20


def test_manifest_and_silver_give_the_same_unusable_set():
    rng = np.random.default_rng(3)
    keys = pd.date_range("2024-07-15", periods=300, freq="10min", tz="UTC")
    scans, sil = [], []
    for k in keys:
        lat = rng.choice([5.0, 12.0, 19.9, 25.0, 30.0, 30.0001, 31.0, 120.0], size=8,
                         p=[.3, .3, .2, .1, .05, .02, .02, .01])
        scans.append((str(k)[:19], list(lat)))
        lm = k + pd.Timedelta(minutes=float(lat.max()))
        sil.append((str(k)[:19], str(max(lm, k + pd.Timedelta(minutes=20))), str(lm)))
    bm = PA.unusable_from_manifest(_manifest(scans))
    bs = HG.unusable_keys(_silver(sil))
    assert bm.size > 3 and np.array_equal(bm, bs)


def test_g2_zero_with_amendment():
    keys = pd.date_range("2024-07-15 10:00", "2024-07-15 14:00", freq="10min", tz="UTC")
    sc = [(str(k)[:16], str(k + pd.Timedelta(minutes=45 if j % 7 == 3 else 20))[:16]) for j, k in enumerate(keys)]
    s = _silver(sc)
    out = HG.compute(_keys([str(t)[:16] for t in pd.date_range("2024-07-15 11:00", "2024-07-15 13:30",
                                                                freq="30min")]), s, CFG)
    g = HG.g2_check(out, len(out), CFG)
    assert g["violations"] == 0 and g["g2_violations"] == 0
    bad = set(HG.unusable_keys(s).tolist())
    assert bad and not set(HG._ns(out["him_scan_key_time"].dropna())) & bad


def _gate_store(tmp_path, done=None, stops=()):
    st = _store(tmp_path, done)
    for x in stops:
        st.put(RUN + x, b"{}")
    return st


def test_backfill_gate_truth_table(tmp_path):
    ok = {"latency_pass": True, "sid": "9a3d4e3b1cb9"}
    ac = {"pass": True, "sid": "9a3d4e3b1cb9", "amendment_sha": PA.AMENDMENT_SHA, "n_unusable_scans": 236}
    bad_file = tmp_path / "bad.yaml"
    bad_file.write_text(PA.AMEND_PATH.read_text(encoding="utf-8").replace("id: 1", "id: 2"), encoding="utf-8")
    no_file = tmp_path / "none.yaml"
    # (done, stops, amendment file, amend_check, require, expected ok, reason / path)
    cases = [
        (ok, (), None, None, True, True, "done"),
        (ok, (), None, ac, True, True, "done"),
        (ok, ("STOP_LATENCY.json",), None, ac, True, False, "STOP"),               # done + STOP: refuse
        (None, ("STOP_LATENCY.json",), None, ac, True, True, "amendment_1"),
        (None, ("STOP_LATENCY.json",), None, None, True, False, "amend-check of this run missing"),
        (None, ("STOP_LATENCY.json",), None, None, False, True, "amendment_1_pending_check"),
        (None, ("STOP_LATENCY.json",), None, dict(ac, **{"pass": False}), True, False, "did not pass"),
        (None, ("STOP_LATENCY.json",), None, dict(ac, sid="ffffffffffff"), True, False, "sid"),
        (None, ("STOP_LATENCY.json",), None, dict(ac, amendment_sha="0" * 64), True, False, "another amendment"),
        (None, ("STOP_LATENCY.json",), no_file, ac, True, False, "no amendment file"),
        (None, ("STOP_LATENCY.json",), no_file, None, False, False, "no amendment file"),
        (None, ("STOP_LATENCY.json",), bad_file, ac, True, False, "amendment file hash"),
        (None, ("STOP_LATENCY.json", "STOP_HTTP-p1of6.json"), None, ac, True, False, "STOP"),
        (None, ("STOP_HTTP-p1of6.json",), None, ac, True, False, "STOP"),
        (None, (), None, ac, True, False, "done.json missing"),
        ({**ok, "sid": "ffffffffffff"}, (), None, ac, True, False, "sid"),
        ({**ok, "latency_pass": False}, (), None, ac, True, False, "latency_pass"),
    ]
    for n, (d, stops, f, a, req, want, why) in enumerate(cases):
        st = _gate_store(tmp_path / f"t{n}", d, stops)
        g, r = HG.backfill_gate(st, RUN, SIL, "9a3d4e3b1cb9", CFG, amend_check=a, require_amend_check=req,
                                amend_path=f)
        assert g == want, (n, r["reason"])
        assert why in (r["path"] if want else r["reason"]), (n, r)
    # dq.json still required on the amendment path
    st = _store(tmp_path / "dq", None, "STOP_LATENCY.json", "2025-07-04")
    g, r = HG.backfill_gate(st, RUN, SIL, "9a3d4e3b1cb9", CFG, amend_check=ac)
    assert not g and "without dq.json" in r["reason"]
