"""P4H H2 — jobs himawari_smoke / himawari_backfill on a local store with a fake S3 bucket (no network):
pre-registration guard, R2 prefixes exactly as approved, complete-scan rule (7/8 -> unusable), available_time,
latency STOP rule and its boundaries, outage days, keep-list crops only, resume without re-download, put-if-absent,
retry / stop file, smoke preflight (header layout + ISatSS vs FLDK cross-check), backfill guard, fetch_run mirror,
workflow + requirements."""
import io
import json
import sys
from argparse import Namespace
from datetime import timedelta
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
import yaml

sys.path.insert(0, str(Path(__file__).parent))
import _himawari_fakes as FK  # noqa: E402

from src.ingestion import himawari_backfill as HB  # noqa: E402
from src.ingestion import himawari_hsd as HSD  # noqa: E402
from src.ingestion import himawari_isatss as I  # noqa: E402
from src.ingestion import himawari_s3 as S  # noqa: E402
from src.models import cloud_train as CT  # noqa: E402
from src.models import himawari_job as HJ  # noqa: E402
from src.models import p4h as P4H  # noqa: E402
from src.realtime import common as C  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
# the 47 city pixels of H1 (reports/p4h/h1_pixels.json, is_city_pixel of the IMERG Silver)
CITY = [3980857, 3980858, 3984457, 3984458, 3984459, 3984460, 3988056, 3988057, 3988058, 3988059, 3988060, 3991656,
        3991657, 3991658, 3991659, 3995255, 3995256, 3995257, 3995258, 3995259, 3995260, 3998853, 3998854, 3998855,
        3998856, 3998857, 3998858, 3998859, 3998860, 4002453, 4002454, 4002455, 4002456, 4002457, 4002458, 4002459,
        4002460, 4006053, 4006054, 4006055, 4006057, 4006058, 4006059, 4006060, 4009658, 4009659, 4013258]


# ------------------------------------------------------------------------------------------------- fixtures
def put_city_silver(store_root: Path) -> None:
    pids = I.pixel_id(*np.meshgrid(np.arange(30), np.arange(28), indexing="ij")).ravel()
    df = pd.DataFrame({"pixel_id": pids, "is_city_pixel": np.isin(pids, CITY)})
    p = store_root / HB.PIXELS_KEY
    p.parent.mkdir(parents=True, exist_ok=True)
    df.to_parquet(p, index=False)


def smoke_bucket(late: dict | None = None, shift=(0, 0)) -> FK.FakeBucket:
    b = FK.FakeBucket()
    segs = {ch: FK.fldk_segments_from_field(ch, shift) for ch in ("C13", "C08")}
    for day in HB.SMOKE_DAYS:
        for hhmm in ("0600", "1200", "1800"):
            kt = FK.utc(f"{day}T{hhmm[:2]}:{hhmm[2:]}:00")
            FK.add_scan(b, kt, late=(late or {}).get(hhmm))
            for ch, band in (("C13", 13), ("C08", 8)):
                for s in (3, 4):
                    b.put(HSD.fldk_key(kt, band, s), segs[ch][s], kt + timedelta(minutes=12))
        FK.add_scan(b, FK.utc(f"{day}T06:10:00"), skip=("C08", "T027"))          # 7 / 8 -> unusable
        b.put(f"AHI-L2-FLDK-ISatSS/{day[:4]}/{day[5:7]}/{day[8:]}/0602/OR_HFD-010-x.nc", b"x", FK.utc(f"{day}T06:20:00"))
    return b


def client_for(b: FK.FakeBucket, sleeps=None) -> S.Client:
    return S.Client(session=b, min_interval_s=0.0, sleep=(sleeps.append if sleeps is not None else (lambda s: None)))


@pytest.fixture()
def env(tmp_path, monkeypatch):
    monkeypatch.setattr(HJ, "ROOT", tmp_path / "ws")
    monkeypatch.setattr(CT, "ROOT", tmp_path / "ws")
    put_city_silver(tmp_path / "store")
    return tmp_path


def args(env, job="himawari_smoke", part="1/1", run_id="testrun0001", plan=False):
    return Namespace(job=job, part=part, store=f"local:{env / 'store'}", run_id=run_id, max_minutes=300.0,
                     plan=plan)


def gets(b: FK.FakeBucket) -> int:
    return sum(1 for url, p in b.calls if not url.endswith("/"))


# ------------------------------------------------------------------------------------------------- guard / prefixes
def test_prereg_guard(tmp_path):
    raw = yaml.safe_load(P4H.CFG_PATH.read_text(encoding="utf-8"))
    assert P4H.prereg_sha(raw) == P4H.PREREG_SHA_P4H == "c991d8673b8977d00da9da4205edb1557facf8fce56a4ab7a61b100cc9bfa134"
    fg = (ROOT / "src/models/p4fg.py").read_text(encoding="utf-8")     # same method as p4fg.prereg_sha (:90-91)
    assert 'hashlib.sha256(json.dumps(raw["pre_registered"], sort_keys=True).encode()).hexdigest()' in fg
    dec = ROOT / "docs/agent_runs/DECISIONS.md"
    if dec.is_file():
        assert P4H.PREREG_SHA_P4H in dec.read_text(encoding="utf-8")
    ok = dict(raw, himawari_job={"min_interval_s": 1.0})               # non-binding change: accepted
    p = tmp_path / "ok.yaml"
    p.write_text(yaml.safe_dump(ok), encoding="utf-8")
    assert P4H.load_cfg(p)["himawari_job"]["min_interval_s"] == 1.0
    raw["pre_registered"]["availability"]["floor_min"] = 30
    p = tmp_path / "bad.yaml"
    p.write_text(yaml.safe_dump(raw), encoding="utf-8")
    with pytest.raises(RuntimeError, match="stop and ask"):
        P4H.load_cfg(p)


APPROVED = {"lake/v1/runs/himawari_smoke/", "lake/v1/runs/himawari_backfill/", "lake/v1/bronze/himawari9/",
            "lake/v1/silver/himawari/"}


def test_r2_prefixes_exactly_approved(tmp_path):
    # the union over both jobs is exactly the 4 approved prefixes; the smoke has only its run prefix (D247)
    assert set().union(*(HJ.allowed_prefixes(j) for j in HJ.JOBS)) == APPROVED
    assert set(HJ.allowed_prefixes("himawari_smoke")) == {"lake/v1/runs/himawari_smoke/"}
    smoke = HJ.open_job_store(f"local:{tmp_path / 'sm'}", "himawari_smoke")
    for k in ("lake/v1/silver/himawari/sid=x/date=2024-07-15/part.parquet",
              "lake/v1/bronze/himawari9/sid=x/manifest/date=2024-07-15/manifest.parquet"):
        with pytest.raises(C.KeyRefused):
            smoke.put(k, b"x")
    for job in HJ.JOBS:
        st = HJ.open_job_store(f"local:{tmp_path / job}", job)
        assert set(st.allowed) == set(HJ.allowed_prefixes(job))
        assert st.overwritable == {f"lake/v1/runs/{job}/latest.json"}
        for bad in ("lake/v1/runs/p4fg/x.json", "lake/v1/gold/met_training/table_v4_him/x.parquet",
                    "lake/v1/bronze/openmeteo_conv/x", "lake/v1/silver/nwp_conv/x", "lake/v1/bronze/himawari8/x",
                    "lake/v1/serving/replay/pkg=2026-12/x", "lake/v1/data/silver/met/x", "lake/v1/runs/himawari_x/a",
                    "lake/v1/silver/himawari/../gold/x"):
            with pytest.raises(C.KeyRefused):
                st.put(bad, b"x")
        ok_key = f"{HJ.allowed_prefixes(job)[-1]}sid=x/date=2024-07-15/x.json"
        assert st.put(ok_key, b"x") == "uploaded"
        with pytest.raises(C.KeyRefused):
            st.put(ok_key, b"y", overwrite=True)
    other = [j for j in HJ.JOBS if j != "himawari_smoke"][0]
    st = HJ.open_job_store(f"local:{tmp_path / 's2'}", "himawari_smoke")
    with pytest.raises(C.KeyRefused):
        st.put(f"lake/v1/runs/{other}/x.json", b"x")
    # existing jobs unchanged (cloud_train.py is not modified by P4H, D246-a)
    assert CT.EXTRA_PREFIXES == {"p4fg_smoke": ("lake/v1/gold/met_training/table_v3",),
                                 "p4fg": ("lake/v1/gold/met_training/table_v3",),
                                 "p4fg_final": ("lake/v1/serving/replay/pkg=2026-11b/",),
                                 "nwpconv_backfill": ("lake/v1/bronze/openmeteo_conv/", "lake/v1/silver/nwp_conv/")}
    assert not set(HJ.JOBS) & set(CT.JOBS)


def test_days_parts_keep_list_and_run_ids():
    days = HB.backfill_days()
    assert len(days) == 368 and days[0] == "2024-05-01" and days[-1] == "2025-10-31"
    assert sum(HB.is_outage_day(d) for d in days) == 20 and not HB.is_outage_day("2025-10-11")
    for n in range(1, 10):
        got = [d for i in range(1, n + 1) for d in HJ.part_days(days, i, n)]
        assert got == days
    assert set(HB.SMOKE_DAYS) == {"2024-07-15", "2025-09-30"} and set(HB.SMOKE_DAYS) <= set(HB.KEEP_DAYS)
    assert {"2024-09-06", "2024-09-08", "2025-06-21", "2025-08-26", "2025-09-29", "2025-10-06", "2025-10-07",
            "2024-09-05"} <= set(HB.KEEP_DAYS) and len(HB.KEEP_DAYS) == 15     # 10 listed days + 5 previous UTC days
    fg = yaml.safe_load((ROOT / "configs/model_p4fg.yaml").read_text(encoding="utf-8"))["pre_registered"]["replay"]
    assert fg["yagi"] == ["2024-09-06", "2024-09-08"] and fg["matmo"] == ["2025-10-06", "2025-10-07"]
    assert fg["wet_test_day"] == "2025-09-30"
    assert P4H.load_cfg()["smoke"]["dates"] == list(HB.SMOKE_DAYS)
    a, b = HJ.run_id_for("himawari_smoke"), HJ.run_id_for("himawari_backfill")
    assert a != b and len(a) == 12 and a == HJ.run_id_for("himawari_smoke")
    from src.models import p4d as PD                                  # P4FG code files do not include P4H files
    assert not any("himawari" in f or f.endswith("p4h.py") for f in PD.CODE_FILES + CT.CODE_FILES)


# ------------------------------------------------------------------------------------------------- HTTP client
def test_client_retry_stop_and_pagination():
    b = FK.FakeBucket(page=2)
    for k in range(5):
        b.put(f"AHI-L2-FLDK-ISatSS/2024/07/15/0600/k{k}", b"abc", FK.utc("2024-07-15T06:12:00"))
    sleeps = []
    c = client_for(b, sleeps)
    got = c.list("AHI-L2-FLDK-ISatSS/2024/07/15/0600/")
    assert len(got["contents"]) == 5 and got["pages"] == 3
    b.fail = [500]
    body, sha = c.get("AHI-L2-FLDK-ISatSS/2024/07/15/0600/k1")
    assert body == b"abc" and sleeps == [60.0] and c.log["retries"] == 1 and c.consecutive_errors == 0
    b.fail = ["exc", 503]
    with pytest.raises(S.HttpError):
        c.get("AHI-L2-FLDK-ISatSS/2024/07/15/0600/k1")
    assert c.consecutive_errors == 1
    with pytest.raises(S.HttpError):                                   # 404 after the retry is an HTTP error too
        c.get("AHI-L2-FLDK-ISatSS/missing")
    b.fail = [500] * 6
    for _ in range(2):
        with pytest.raises(S.HttpError):
            c.get("AHI-L2-FLDK-ISatSS/2024/07/15/0600/k1")
    with pytest.raises(S.HttpStop):                                    # 5th consecutive error -> stop
        c.get("AHI-L2-FLDK-ISatSS/2024/07/15/0600/k1")


def test_latency_rule_boundaries():
    base = [13.0] * 99
    assert HB.latency_verdict(base + [25.0])["pass"]                    # exactly 1 % > 20 min: not > 1 %
    assert not HB.latency_verdict(base[:-1] + [25.0, 25.0])["pass"]     # 2 %
    assert HB.latency_verdict(base + [30.0])["pass"]                    # exactly 30 min: not > 30
    v = HB.latency_verdict(base * 3 + [30.01])
    assert not v["pass"] and v["n_gt30"] == 1
    assert not HB.latency_verdict([])["pass"]


# ------------------------------------------------------------------------------------------------- day processing
def test_day_rules_available_time_keep_list_and_adoption(env):
    st = HJ.open_job_store(f"local:{env / 'store'}", "himawari_backfill")
    pixels, rec = HB.silver_pixels(st)
    assert rec["union"] == 224 and rec["city"] == 47 and rec["ring"] == 177
    b = FK.FakeBucket()
    day = "2024-07-16"                                                  # not a keep day
    FK.add_scan(b, FK.utc(f"{day}T00:00:00"))
    FK.add_scan(b, FK.utc(f"{day}T00:10:00"), late={("C13", "T017"): 25.0})
    FK.add_scan(b, FK.utc(f"{day}T00:20:00"), skip=("C13", "T016"))
    state = {}
    lay = HB.official_layout(HB.silver_id())
    r = HB.process_day(day, client_for(b), st, pixels, state, lay)
    dq = r["dq"]
    assert dq["scans_usable"] == 2 and dq["unusable"] == {"0020": "incomplete 7/8"} and len(dq["missing_hhmm"]) == 142
    assert dq["status"] == "ok" and dq["rows"] == 2 * 224 and dq["latency_min_used_objects"]["n_gt20"] == 1
    k = HB.keys(day, lay)
    sid = HB.silver_id()
    assert k["silver"] == f"lake/v1/silver/himawari/sid={sid}/date={day}/part.parquet"
    assert k["manifest"] == f"lake/v1/bronze/himawari9/sid={sid}/manifest/date={day}/manifest.parquet"
    assert k["crops"] not in st.list(k["crops"]) and k["silver"] in st.list(k["silver"])
    sil = pd.read_parquet(io.BytesIO(st.get(k["silver"])))
    av = sil.groupby("scan_key_time")["available_time"].first()
    assert av.iloc[0] == pd.Timestamp(f"{day}T00:20:00Z") and av.iloc[1] == pd.Timestamp(f"{day}T00:35:00Z")
    assert sil["pixel_id"].nunique() == 224 and set(I.STAT_COLUMNS) <= set(sil.columns)
    man = pd.read_parquet(io.BytesIO(st.get(k["manifest"])))
    assert man["used"].sum() == 16 and (~man["used"]).sum() == 7 and man.loc[man["used"], "sha256"].str.len().eq(64).all()
    assert set(man["etag"].str.len()) == {32}
    # adoption: same code -> no request at all; put-if-absent keeps the bytes
    b.calls.clear()
    r2 = HB.process_day(day, client_for(b), st, pixels, {}, lay)
    assert r2["adopted"] and not b.calls and sorted(r2["latencies"]) == sorted(r["latencies"])
    assert st.put(k["silver"], st.get(k["silver"])) == "exists_identical"
    with pytest.raises(C.ObjectConflict):
        st.put(k["silver"], b"other bytes")
    # put-if-absent per sid: another sid writes its own objects next to the old ones (no conflict, no overwrite)
    lay2 = HB.official_layout("0123456789ab")
    r3 = HB.process_day(day, client_for(b), st, pixels, {}, lay2)
    assert not r3["adopted"] and HB.keys(day, lay2)["silver"] in st.list(HB.keys(day, lay2)["silver"])
    assert st.get(HB.keys(day, lay2)["silver"]) == st.get(k["silver"])
    # a dq of other Silver code under the same sid is never adopted nor overwritten
    d2 = "2024-07-17"
    st.put(HB.keys(d2, lay)["dq"], json.dumps({"silver_code_sha": "0" * 16}).encode())
    with pytest.raises(HB.DayConflict):
        HB.process_day(d2, client_for(b), st, pixels, {}, lay)
    # keep day -> crops written (raw int16 of both bands)
    kd = "2025-08-25"
    FK.add_scan(b, FK.utc(f"{kd}T23:50:00"))
    HB.process_day(kd, client_for(b), st, pixels, {}, lay)
    z = np.load(io.BytesIO(st.get(HB.keys(kd, lay)["crops"])))
    assert z["b13_raw"].shape[0] == 1 and z["b08_raw"].dtype == np.int16


def test_outage_days(env):
    st = HJ.open_job_store(f"local:{env / 'store'}", "himawari_backfill")
    pixels, _ = HB.silver_pixels(st)
    b = FK.FakeBucket()
    for hhmm in ("1500", "1520", "1530"):
        FK.add_scan(b, FK.utc(f"2025-10-11T{hhmm[:2]}:{hhmm[2:]}:00"))
    lay = HB.official_layout(HB.silver_id())
    r = HB.process_day("2025-10-11", client_for(b), st, pixels, {}, lay)
    assert r["dq"]["status"] == "partial_outage" and r["dq"]["scans_usable"] == 2
    assert r["dq"]["outage_slots"][0] == "1530" and len(r["dq"]["outage_slots"]) == 51
    b.calls.clear()
    r = HB.process_day("2025-10-12", client_for(b), st, pixels, {}, lay)
    assert r["dq"]["status"] == "himawari_outage" and gets(b) == 0 and len(b.calls) == 1
    k = HB.keys("2025-10-12", lay)
    assert k["dq"] in st.list(k["dq"]) and k["silver"] not in st.list(k["silver"])


# ------------------------------------------------------------------------------------------------- jobs end to end
def test_smoke_end_to_end_resume_guard_and_fetch(env):
    b = smoke_bucket()
    rc = HJ.run(args(env), client=client_for(b))
    assert rc == 0
    st = HJ.open_job_store(f"local:{env / 'store'}", "himawari_smoke")
    pre = CT.run_prefix("himawari_smoke", "testrun0001")
    done = json.loads(st.get(pre + "done.json"))
    assert done["crosscheck_pass"] and done["layout_pass"] and done["latency_pass"]
    assert done["best_shift_dr_dc"] == "0,0" and done["silver_code_sha"] == I.silver_code_sha()
    assert done["sid"] == HB.silver_id()
    # the smoke writes NOTHING outside lake/v1/runs/himawari_smoke/ (D247)
    root = env / "store"
    written = {p.relative_to(root).as_posix() for p in root.rglob("*") if p.is_file()} - {HB.PIXELS_KEY}
    assert written and all(w.startswith("lake/v1/runs/himawari_smoke/") for w in written)
    lay = HB.smoke_layout(pre, HB.silver_id())
    assert lay["silver"] == f"{pre}lake/silver/himawari/sid={HB.silver_id()}/"
    pf = json.loads(st.get(CT.file_key("himawari_smoke", "testrun0001", "reports/p4h_cloud/himawari_smoke/preflight.json")))
    assert len(pf["scans"]) == 6 and all(len(s["offsets"]) == 8 for s in pf["scans"])
    assert pf["scans"][0]["offsets"]["C08-T026"] == [1650, 550] and pf["scans"][0]["offsets"]["C13-T017"] == [1100, 1100]
    for day in HB.SMOKE_DAYS:
        k = HB.keys(day, lay)
        for kind in ("crops", "manifest", "silver", "dq"):
            assert k[kind] in st.list(k[kind]), (day, kind)
        dq = json.loads(st.get(k["dq"]))
        assert dq["scans_usable"] == 3 and dq["rows"] == 3 * 224 and dq["unusable"] == {"0610": "incomplete 7/8"}
        assert "0602" not in dq["missing_hhmm"] and len(dq["missing_hhmm"]) == 141
    summ = json.loads(st.get(pre + "summary.json"))
    assert summ["latency"]["pass"] and summ["latency"]["n_used_objects"] == 2 * 3 * 8
    assert summ["timing"]["objects"] == 48 and summ["timing"]["recommended_parts"] >= 1
    n_get = gets(b)
    assert n_get == 48 + 6 * (8 + 4)                                    # days + preflight (ISatSS 8 + FLDK 4)
    # resume: a second dispatch downloads nothing and changes nothing
    b.calls.clear()
    assert HJ.run(args(env), client=client_for(b)) == 0 and not b.calls
    # backfill guard: refused without a passed smoke, accepted (plan) after it
    empty = env / "store2"
    put_city_silver(empty)
    a2 = Namespace(**{**vars(args(env, job="himawari_backfill", part="1/8", run_id="bf1")), "store": f"local:{empty}"})
    assert HJ.run(a2, client=client_for(FK.FakeBucket())) == HJ.EXIT["refused"]
    assert HJ.smoke_ok(st)[0]
    assert HJ.run(args(env, job="himawari_backfill", part="2/8", run_id="bf1", plan=True)) == 0
    assert HJ.run(args(env, job="himawari_smoke", part="1/2")) == HJ.EXIT["refused"]
    # fetch_run mirrors the run prefix to reports/p4h/cloud/<job>/<run_id>/ (mirror only) and verifies the markers
    from src.models import fetch_run as FR
    dest = env / "dest"
    log = FR.fetch(st, "himawari_smoke", "testrun0001", dest)
    m = dest / "reports/p4h/cloud/himawari_smoke/testrun0001"
    assert (m / "done.json").is_file() and log["installed"] == [] and "himawari_smoke" in FR.MIRROR_ONLY_JOBS
    v = FR.verify(m, "himawari_smoke", "testrun0001")
    assert v["ok"] and v["markers"] == 4 and v["done_json"]
    assert max(p.stat().st_size for p in m.rglob("*") if p.is_file()) < 2_000_000      # no large data


def test_smoke_latency_stop_and_crosscheck_shift(env):
    b = smoke_bucket(late={"1200": {("C13", "T016"): 35.0}})
    assert HJ.run(args(env, run_id="late1"), client=client_for(b)) == HJ.EXIT["latency"]
    st = HJ.open_job_store(f"local:{env / 'store'}", "himawari_smoke")
    pre = CT.run_prefix("himawari_smoke", "late1")
    assert pre + "STOP_LATENCY.json" in st.list(pre) and pre + "done.json" not in st.list(pre)
    assert json.loads(st.get(pre + "STOP_LATENCY.json"))["n_gt30"] == 2
    assert not HJ.smoke_ok(st)[0]                                       # latest smoke run has no done.json
    # a consistent 1-pixel shift of FLDK is detected and recorded (pass), on a fresh store
    env2 = env / "e2"
    put_city_silver(env2 / "store")
    a = Namespace(**{**vars(args(env, run_id="shift1")), "store": f"local:{env2 / 'store'}"})
    assert HJ.run(a, client=client_for(smoke_bucket(shift=(0, -1)))) == 0
    st2 = HJ.open_job_store(f"local:{env2 / 'store'}", "himawari_smoke")
    assert json.loads(st2.get(CT.run_prefix("himawari_smoke", "shift1") + "done.json"))["best_shift_dr_dc"] == "0,-1"


def test_crosscheck_failure_writes_stop(env, monkeypatch):
    b = smoke_bucket()
    real = HSD.compare_shifts
    calls = {"n": 0}

    def flip(*a, **k):                                                  # inconsistent best shift on the 2nd scan
        calls["n"] += 1
        r = real(*a, **k)
        return r | {"best": "1,1"} if calls["n"] == 3 else r
    monkeypatch.setattr(HSD, "compare_shifts", flip)
    assert HJ.run(args(env, run_id="xc1"), client=client_for(b)) == HJ.EXIT["crosscheck"]
    st = HJ.open_job_store(f"local:{env / 'store'}", "himawari_smoke")
    pre = CT.run_prefix("himawari_smoke", "xc1")
    assert pre + "STOP_CROSSCHECK.json" in st.list(pre)
    assert not any(k.startswith("lake/v1/silver/himawari/date=") for k in st.list("lake/v1/silver/himawari/"))


def test_http_stop_file(env):
    b = smoke_bucket()
    b.fail = [500] * 40
    assert HJ.run(args(env, run_id="http1"), client=client_for(b)) == HJ.EXIT["http"]
    st = HJ.open_job_store(f"local:{env / 'store'}", "himawari_smoke")
    pre = CT.run_prefix("himawari_smoke", "http1")
    assert any(k.startswith(pre + "STOP_HTTP-") for k in st.list(pre))


def test_backfill_recomputes_smoke_days_on_official_sid_paths(env, monkeypatch):
    """Only the backfill writes the official prefixes; it recomputes the smoke days (downloads again) under sid=..."""
    assert HJ.run(args(env), client=client_for(smoke_bucket())) == 0
    monkeypatch.setattr(HJ, "days_of", lambda job: list(HB.SMOKE_DAYS))
    b = smoke_bucket()
    assert HJ.run(args(env, job="himawari_backfill", part="1/1", run_id="bf2"), client=client_for(b)) == 0
    assert gets(b) == 48                                                # the two days again, no preflight
    st = HJ.open_job_store(f"local:{env / 'store'}", "himawari_backfill")
    sid = HB.silver_id()
    for day in HB.SMOKE_DAYS:
        k = HB.keys(day, HB.official_layout(sid))
        assert all(k[x] in st.list(k[x]) for x in ("crops", "manifest", "silver", "dq"))
        assert f"/sid={sid}/" in k["silver"] and f"/sid={sid}/" in k["manifest"]
    pre = CT.run_prefix("himawari_backfill", "bf2")
    assert json.loads(st.get(pre + "done.json"))["sid"] == sid
    marks = st.list(pre + "markers/")
    assert marks and all(f"-sid{sid}.done.json" in m for m in marks)


def test_sid_definition_changes_with_code_and_schema(tmp_path, monkeypatch):
    a = HB.silver_id()
    assert len(a) == 12 and int(a, 16) >= 0 and a == HB.silver_id()
    for f in HB.SID_CODE:                                               # copy of the tree: same sid
        (tmp_path / f).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / f).write_bytes((ROOT / f).read_bytes())
    monkeypatch.setattr(P4H, "ROOT", tmp_path)
    assert HB.silver_id() == a
    f0 = tmp_path / HB.SID_CODE[0]
    f0.write_bytes(f0.read_bytes() + b"\n# changed\n")                 # a code change changes the sid
    b = HB.silver_id()
    assert b != a
    monkeypatch.setattr(HB, "SILVER_SCHEMA_VERSION", "him-silver-v2")   # a schema bump changes it too
    assert HB.silver_id() not in (a, b)
    monkeypatch.setattr(P4H, "PREREG_SHA_P4H", "0" * 64)               # and the pre-registration hash
    c = HB.silver_id()
    monkeypatch.undo()
    assert c not in (a, b) and HB.silver_id() == a
    assert sorted(HB.SID_CODE) == HB.SID_CODE and "src/ingestion/himawari_isatss.py" in HB.SID_CODE
    r0 = HJ.run_id_for("himawari_backfill")                             # the run id follows the sid
    monkeypatch.setattr(HJ, "sid", lambda: "ffffffffffff")
    assert HJ.run_id_for("himawari_backfill") != r0
    assert HJ.unit_id("day-2024-07-15", "abc") == "day-2024-07-15-sidabc"


# ------------------------------------------------------------------------------------------------- workflow
def test_workflow_and_requirements():
    wf = yaml.safe_load((ROOT / ".github/workflows/train.yml").read_text(encoding="utf-8"))
    assert {"himawari_smoke", "himawari_backfill"} <= set(wf[True]["workflow_dispatch"]["inputs"]["job"]["options"])
    steps = {s.get("name"): s for s in wf["jobs"]["train"]["steps"]}
    him = steps["Himawari backfill"]
    assert "src.models.himawari_job" in him["run"] and "--max-minutes 300" in him["run"]
    assert "startsWith(inputs.job, 'himawari')" in him["if"] and "himawari" in steps["Train"]["if"]
    assert set(him["env"]) == {"PYTHONUNBUFFERED", "JOB", "PART", "R2_ACCOUNT_ID", "R2_ACCESS_KEY_ID",
                               "R2_SECRET_ACCESS_KEY", "R2_BUCKET"}
    tests = steps["Offline tests of the training entry point"]["run"]
    for t in ("test_himawari_isatss.py", "test_himawari_hsd.py", "test_himawari_job.py"):
        assert t in tests
    req = (ROOT / "requirements-train.txt").read_text(encoding="utf-8").splitlines()
    from importlib.metadata import version
    assert f"h5py=={version('h5py')}" in req and not any(r.startswith("pyproj") for r in req)
