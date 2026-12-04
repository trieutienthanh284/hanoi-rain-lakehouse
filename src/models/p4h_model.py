"""P4H H3 — Himawari model round: units, fits and gates of the cloud jobs `p4h_smoke` and `p4h` (driver:
src/models/p4h_job.py). TASK_P4H_HIMAWARI.md H3/H4; design configs/model_p4h.yaml `pre_registered` (sha256 c991d867…,
DECISIONS D244, public commit 2d70f940). Not a flood model; labels are IMERG (satellite estimate), not rain gauges.
v1 stays the official model (D215); nothing here goes to live serving.

Base model B0 = Model 1-B (b15x500) of the P4FG source run b78c32e05627, fitted with the SAME functions: p4fg.run_fit
(PE.cv_fit inner blocked CV, inner OOF, Platt cross-fit, cut rules, w = None) is called unchanged; only the feature
list and the loader are swapped inside `patched()` (module attributes restored on exit, the pattern of p4fg.env()).
src/models/p4fg.py, p4fg_gates.py and cloud_train.py are NOT modified, so the P4FG run ids stay as they are.

Configuration: p4fg.load_cfg (P4FG hash D214 + P4E hash D189 checked; smoke = the P4FG smoke block,
configs/model_p4fg.yaml:176-192) + cfg["p4h"] = p4h.load_cfg() (P4H hash D244 checked). Non-binding run constants of
this module (backfill run, sid, R2 budget, planning) live here, NOT in configs/model_p4h.yaml: that file is a code
file of the running Himawari backfill (himawari_job.CODE_FILES), so any edit would change its run id (DECISIONS D249).

Protocol amendment 1 (configs/p4h_amendment_1.yaml, sha c19a0d40…, user 2026-12-02, DECISIONS D253): scans with an
object > 30 min late are unusable (dropped when Gold is built, src/gold/p4h_him.py); the backfill gate accepts the
STOP_LATENCY.json of run 3029cbd7c290 only with the amendment file of that hash and a passing `amend-check` of this run.

Units (stage):
  0 amend-check          gate: amendment 1 on every day manifest of the backfill sid -> amend_latency.json (usable-
                         scan latency rule, unusable scan key times, AMENDMENT_SHA); rule fails -> STOP_AMEND.json
    preflight            gate: R2 budget (<= 10 GB, D243-7), Himawari backfill gate, pixel sets
    parity               gate: B0 effective config vs the P4FG source run on the 35 pre-registered items (STOP else)
  1 feat-YYYY-MM         Gold table_v2 month, reused (never built)       nwp-YYYY-MM  set-B NWP columns, reused
    him-YYYY-MM          Gold Himawari side table (src/gold/p4h_him.py) -> lake/v1/gold/met_training/table_v4_him/
  2 g2                   gate: P4D G2 of the Gold + NWP NaN shares + Himawari partitions (G2 = 0) + set-B label check
  3 base-s<f>-lead<L>    evaluation rows (city; P4FG run_base); full run: equal to the source run's base rows (STOP)
    fit-<spec>-...       B0 b15x500, H-a `ha`, H-all `habc` (report only)
  4 sel-a                gate: P4G.5 accept_all, H-a vs current (= B0)
  5 fit-sb-...           H-b on top of the current model (resolved from sel-a: hb or hab)
  6 sel-b                gate
  7 fit-sc-...           H-c on top of the current model (hc / hac / hbc / habc = alias of the H-all fit)
  8 sel-c                gate -> compare/selection_chain.json (model_p4h = current)
  9 cmp, fss             report gates: comparison table (v1 (B) + persistence of the source run, B0, H-a, H-b, H-c,
                         H-all), P4E shadow gate (D189) of model_p4h vs v1 (B), 7.6 CSI / POD / FSS per step, oracle gap
                         per step from the source run's Oracle B (no oracle refit)
 10 figs                 figures
 11 compare-done         summary; the winner writes SELECTION.json + COMPARE_DONE.json (+ SMOKE_OK.json in the smoke)
Events, Matmo, 2026 data, P4B.6 results and REPLAY are never inputs of a selection (shadow gate = report only).
"""
from __future__ import annotations

import contextlib
import hashlib
import inspect
import json
import re
import time
from pathlib import Path

import numpy as np
import pandas as pd

from src.gold import p4h_him as HG
from src.models import p4b as PB
from src.models import p4d as PD
from src.models import p4e as PE
from src.models import p4fg as FG
from src.models import p4fg_gates as G
from src.models import p4h as P4H
from src.models import p4h_amend as PA

CODE_ROOT = Path(__file__).resolve().parents[2]
OUT = "reports/p4h_model"
NOT_FLOOD = PD.NOT_FLOOD
LAKE = "lake/v1/"
P4H_CODE = ["src/models/p4h_model.py", "src/models/p4h_job.py", "src/gold/p4h_him.py", "src/models/p4h.py",
            "src/ingestion/himawari_isatss.py", "configs/model_p4h.yaml", "src/models/p4h_amend.py",
            "configs/p4h_amendment_1.yaml"]
CODE_FILES = list(dict.fromkeys(FG.CODE_FILES + P4H_CODE))
# ---- non-binding run constants (DECISIONS D249) -------------------------------------------------------------------
BACKFILL_RUN = {"job": "himawari_backfill", "run_id": "3029cbd7c290"}   # H2-S / D248; dispatched 2026-11-30 ~22:45
SID = "9a3d4e3b1cb9"                                                    # Silver id of that run (H2b, D247)
SILVER_PREFIX = f"{LAKE}silver/himawari/sid={SID}/"
MANIFEST_PREFIX = f"{LAKE}bronze/himawari9/sid={SID}/manifest/"         # date=D/manifest.parquet (himawari_backfill.keys)
AMEND_REL = f"{OUT}/amend/amend_latency.json"
R2_MAX_TOTAL_GB = 10.0                                                  # D243-7 (small paid overage accepted above)
R2_PROJECTED_GB = {"gold": 0.35, "run": 0.30, "smoke_gold": 0.12, "smoke_run": 0.03}
FIT_MIN_99 = 1.86          # P4FG measured minutes per stage-3 fit unit incl. inner CV (b78c32e05627), 99 features
PART_OVERHEAD_MIN = 6.0    # P4FG measured overhead 3-9 min per part (setup, Gold / NWP download, mirror)
PART_TARGET_MIN, PART_HARD_MIN = 250.0, 320.0                           # P4FG pre_registered.planning
B0 = FG.B0                                                              # b15x500
HALL = "habc"                                                           # H-all: B0 + all 27 Himawari columns
STEP_SPEC = {"a": "ha", "b": "sb", "c": "sc"}
SEL = {"a": "sel-a", "b": "sel-b", "c": "sel-c"}
STAGE = {"sel-a": 4, "sb": 5, "sel-b": 6, "sc": 7, "sel-c": 8}
LAST_OPENING_STAGE = 2
CLOSING = ("cmp", "fss", "figs", "compare-done")
DRILL_GATE = "sel-a"
HIM = "him_"
NAMES = {"v1B": "v1b", "Model1-B": B0, "H-a": "ha", "H-b": "sb", "H-c": "sc", "H-all": HALL}
_ORIG = {"spec_def": FG.spec_def, "spec_features": FG.spec_features, "load": FG.load}


# ============================================================================ configuration
def load_cfg(smoke: bool = False) -> dict:
    """P4FG configuration (hashes D214 + D189 checked) with the P4H pre-registration (D244 checked) under 'p4h'."""
    cfg = FG.load_cfg(smoke=smoke)
    cfg["p4h"] = P4H.load_cfg()
    cfg["p4h_amend"] = PA.load_amendment()          # amendment 1 hash guard (D253)
    return cfg


def prereg(cfg: dict) -> dict:
    return cfg["p4h"]["pre_registered"]


def leads(cfg):
    return FG.leads(cfg)


def thresholds(cfg):
    return FG.thresholds(cfg)


def folds(cfg):
    return FG.folds(cfg)


def him_months(cfg: dict) -> list[tuple[int, int]]:
    """Months of the Himawari side table built by this run: the set-B months (smoke: the months holding a smoke
    day, p4fg.run_months)."""
    return FG.run_months(cfg)


def hid_for(cfg: dict) -> str:
    return HG.gold_him_id(SID, P4H.PREREG_SHA_P4H, FG.gold_id(cfg), PA.AMENDMENT_SHA)


def code_sha(files=None) -> str:
    h = hashlib.sha256()
    for f in files or CODE_FILES:
        h.update((CODE_ROOT / f).read_bytes().replace(b"\r\n", b"\n"))
    return h.hexdigest()


# ============================================================================ specs
def canon(groups: str) -> str:
    return "".join(g for g in "abc" if g in groups)


def spec_groups(spec: str) -> str | None:
    m = re.fullmatch(r"h([abc]+)", spec)
    return canon(m.group(1)) if m else None


def him_cols(cfg: dict, groups: str) -> list[str]:
    g = HG.groups(cfg["p4h"])
    return [c for k in canon(groups) for c in g[f"h_{k}"]]


def spec_def(spec: str) -> dict:
    gr = spec_groups(spec)
    if gr is not None:
        return {"ring": True, "hp": FG.DEFAULT_HP, "conv": "", "him": gr}
    if spec in ("sb", "sc"):
        return {"ring": True, "hp": FG.DEFAULT_HP, "conv": "", "step": spec[1]}
    return _ORIG["spec_def"](spec)


def spec_features(ctx, spec: str) -> list[str]:
    gr = spec_groups(spec)
    if gr is None:
        if spec in ("sb", "sc"):
            raise ValueError(f"{spec} must be resolved before fitting")
        return _ORIG["spec_features"](ctx, spec)
    return _ORIG["spec_features"](ctx, B0) + him_cols(ctx.cfg, gr)


def feature_lists(ctx_or_b0, cfg: dict) -> dict:
    """Exact lists per pre_registered spec: B0 (99, P4FG order), B0 + H-a, B0 + H-b, B0 + H-c, H-all (99 + 27)."""
    b0 = list(ctx_or_b0) if isinstance(ctx_or_b0, list) else _ORIG["spec_features"](ctx_or_b0, B0)
    return {"B0": b0, **{f"B0+H-{k}": b0 + him_cols(cfg, k) for k in "abc"}, "H-all": b0 + him_cols(cfg, "abc")}


def fit_id(spec: str, s: int, L: int, thr: float) -> str:
    return PD.fit_id(spec, s, L, thr)


# ============================================================================ patched P4FG functions
@contextlib.contextmanager
def patched():
    """Swap the feature list / loader of p4fg.run_fit and the output folder of p4fg + p4fg_gates (restored on exit);
    every other function (cv_fit, inner_oof, refit, Platt, choose_cut, pooled, accept_step) is the P4FG one."""
    old = (FG.OUT, G.OUT, FG.spec_def, FG.spec_features, FG.load)
    FG.OUT, G.OUT = OUT, OUT
    FG.spec_def, FG.spec_features, FG.load = spec_def, spec_features, load
    try:
        with FG.env():
            yield
    finally:
        FG.OUT, G.OUT, FG.spec_def, FG.spec_features, FG.load = old


def load(ctx, L: int, feats: list[str], months: list | None = None):
    """P4FG loader for the B0 columns (Gold + NWP, smoke days filter), then the Himawari side table LEFT-joined on
    (pixel_id, t0) of frame L; the row count must not change and every row must find its key."""
    hc = [c for c in feats if c.startswith(HIM)]
    base = [c for c in feats if not c.startswith(HIM)]
    if feats[:len(base)] != base:
        raise ValueError("feature order: B0 columns first, then Himawari")
    meta, X = _ORIG["load"](ctx, L, base, months)
    if not hc:
        return meta, X
    return meta, np.hstack([X, him_block(ctx, meta, L, hc)])


def join_him(meta: pd.DataFrame, side: pd.DataFrame, cols: list[str]) -> np.ndarray:
    k = pd.DataFrame({"pixel_id": meta["pixel_id"].to_numpy("int64"),
                      "t0": meta["t0"].astype("datetime64[ns, UTC]").to_numpy()})
    s = side[["pixel_id", "t0"] + cols].copy()
    s["pixel_id"] = s["pixel_id"].astype("int64")
    s["t0"] = s["t0"].astype("datetime64[ns, UTC]").to_numpy()
    j = k.merge(s, on=["pixel_id", "t0"], how="left", validate="one_to_one", indicator=True)
    if len(j) != len(meta):
        raise RuntimeError("Himawari join changed the row count")
    miss = int((j["_merge"] != "both").sum())
    if miss:
        raise RuntimeError(f"{miss} B0 rows without a Himawari side-table key")
    return j[cols].to_numpy("float32")


def him_block(ctx, meta: pd.DataFrame, L: int, cols: list[str]) -> np.ndarray:
    key = (int(L), tuple(cols), len(meta), str(meta["t0"].iloc[0]) if len(meta) else "")
    if ctx._him_cache[0] == key:
        return ctx._him_cache[1]
    t = meta["t0"].dt.tz_convert("UTC")
    yms = sorted(set(zip(t.dt.year.tolist(), t.dt.month.tolist())))
    parts = [pd.read_parquet(ctx.fetch_him(y, m), columns=["pixel_id", "t0"] + cols,
                             filters=[("lead_min", "==", int(L))]) for y, m in yms]
    side = pd.concat(parts, ignore_index=True)
    a = join_him(meta, side, cols)
    ctx._him_cache = (key, a)
    return a


# ============================================================================ context
class Ctx(FG.Ctx):
    """p4fg.Ctx (Gold table_v2 gid, set-B NWP) + the Himawari side table (hid) and the P4FG source run."""

    def __init__(self, cfg, store, job, run_id, mirror, log):
        super().__init__(cfg, store, job, run_id, mirror, log)
        self.hid = hid_for(cfg)
        self._him_cache = (None, None)

    def him_key(self, y: int, m: int, name: str = "part.parquet") -> str:
        return HG.part_key(self.hid, y, m, name)

    def him_local(self) -> Path:
        return FG.root() / "data" / "gold" / "met_training" / "v4" / "table_v4_him" / f"hid={self.hid}"

    def fetch_him(self, y: int, m: int) -> Path:
        k = self.him_key(y, m)
        ls = self.store.list(k)
        if k not in ls:
            raise RuntimeError(f"Himawari side table {y}-{m:02d} missing ({k})")
        p = self.him_local() / f"month={y:04d}-{m:02d}" / "part.parquet"
        self._download(k, ls[k], p)
        return p

    def source_prefix(self) -> str:
        b = prereg(self.cfg)["source"]["base_run"]
        return f"{LAKE}runs/{b['job']}/{b['run_id']}/files/"

    def source_get(self, rel: str, dst: Path | None = None) -> tuple[Path, str]:
        """Read-only copy of a file of the P4FG source run (sha256 returned for the record)."""
        key = self.source_prefix() + rel
        ls = self.store.list(key)
        if key not in ls:
            raise FileNotFoundError(key)
        dst = dst or FG.root() / "data" / "_scratch" / "p4h" / "source" / rel
        self._download(key, ls[key], dst)
        return dst, hashlib.sha256(dst.read_bytes()).hexdigest()


def stop_file(ctx, name: str, obj: dict) -> str:
    from src.realtime import common as C
    key = f"{LAKE}runs/{ctx.job}/{ctx.run_id}/{name}"
    try:
        ctx.store.put(key, json.dumps(obj, indent=1, sort_keys=True, default=str).encode())
    except C.ObjectConflict:
        pass
    return key


# ============================================================================ units and plan
def units(cfg: dict) -> list:
    U = PB.Unit
    pt, hv = FG.primary(cfg), FG.heavy(cfg)
    thr, ls, fs = thresholds(cfg), leads(cfg), folds(cfg)
    sel_thr = [t for t in (pt, hv) if t in thr]
    u = [U("amend-check", "gate", 0), U("preflight", "gate", 0, ("amend-check",)),
         U("parity", "gate", 0, ("preflight",))]
    feat = [U(f"feat-{y}-{m:02d}", "feat", 1, ("preflight",), {"y": y, "m": m}) for y, m in PE.nwp_months(cfg)]
    nwp = [U(f"nwp-{y}-{m:02d}", "nwp", 1, (f"feat-{y}-{m:02d}",), {"y": y, "m": m}) for y, m in PE.nwp_months(cfg)]
    him = [U(f"him-{y}-{m:02d}", "him", 1, (f"feat-{y}-{m:02d}", "parity"), {"y": y, "m": m}) for y, m in
           him_months(cfg)]
    u += feat + nwp + him
    u.append(U("g2", "gate", 2, tuple(x.id for x in feat + nwp + him) + ("parity",)))
    base = [U(PD.base_id(s, L), "base", 3, ("g2",), {"season": s, "lead": L}) for L in ls for s in fs]
    f3 = [U(fit_id(sp, s, L, t), "fit", 3, ("g2",), {"spec": sp, "season": s, "lead": L, "thr": t})
          for sp in (B0, "ha", HALL) for L in ls for s in fs for t in thr]
    u += base + f3
    bids = tuple(b.id for b in base)

    def sel_fits(spec):
        return tuple(fit_id(spec, s, L, t) for L in ls for s in fs for t in sel_thr)
    u.append(U("sel-a", "gate", 4, bids + sel_fits(B0) + sel_fits("ha")))
    f5 = [U(fit_id("sb", s, L, t), "fit", 5, ("sel-a",), {"spec": "sb", "season": s, "lead": L, "thr": t})
          for L in ls for s in fs for t in thr]
    u += f5
    u.append(U("sel-b", "gate", 6, ("sel-a",) + sel_fits("sb")))
    f7 = [U(fit_id("sc", s, L, t), "fit", 7, ("sel-b", fit_id(HALL, s, L, t)),
            {"spec": "sc", "season": s, "lead": L, "thr": t}) for L in ls for s in fs for t in thr]
    u += f7
    u.append(U("sel-c", "gate", 8, ("sel-b",) + sel_fits("sc")))
    allf = tuple(f.id for f in f3 + f5 + f7) + bids
    u.append(U("cmp", "gate", 9, allf + ("sel-c",)))
    u.append(U("fss", "gate", 9, allf + ("sel-c",)))
    u.append(U("figs", "gate", 10, ("cmp", "fss")))
    u.append(U("compare-done", "gate", 11, ("figs",)))
    return u


WORK_PHASES = (("feat", "nwp", "him"), ("base", 3), (5,), (7,))


def _phase_of(u) -> int | None:
    for i, ks in enumerate(WORK_PHASES):
        if u.kind in ks or (u.kind == "fit" and u.stage in ks):
            return i
    return None


def n_features(cfg: dict, spec: str) -> int:
    nb = len(prereg(cfg)["base_model"]["features"])
    if spec in ("sb", "sc"):                   # resolved at run time: plan with the largest candidate
        return nb + len(him_cols(cfg, "ab" if spec == "sb" else "abc"))
    gr = spec_groups(spec)
    return nb + (len(him_cols(cfg, gr)) if gr else 0)


def unit_minutes(cfg: dict, us: list) -> dict:
    """Planning estimate: P4FG measured 1.86 min per stage-3 fit unit (incl. inner CV, b78c32e05627) x features / 99;
    smoke = 0.5 + 0.15 x full (the P4FG smoke rule, p4fg.unit_minutes); gates from P4FG, scaled to this job."""
    smoke = bool(cfg.get("smoke"))
    out = {}
    for u in us:
        if u.kind == "fit":
            m = FIT_MIN_99 * n_features(cfg, u.params["spec"]) / 99.0
            out[u.id] = 0.5 + 0.15 * m if smoke else m
        elif u.kind in ("feat", "nwp"):
            out[u.id] = 0.2
        elif u.kind == "him":
            out[u.id] = 3.0
        elif u.kind == "base":
            out[u.id] = 1.0
        else:
            v = {"amend-check": 4.0, "preflight": 2.0, "parity": 1.0, "g2": 6.0, "sel-a": 4.0, "sel-b": 4.0, "sel-c": 4.0, "cmp": 20.0,
                 "fss": 15.0, "figs": 3.0, "compare-done": 1.0}.get(u.id, 1.0)
            out[u.id] = v * (0.4 if smoke and u.id in ("cmp", "fss", "figs") else 1.0)
    return out


def part_units(us: list, i: int, n: int, cfg: dict) -> list:
    um = unit_minutes(cfg, us)
    out = []
    for ph in range(len(WORK_PHASES)):
        work = [u for u in us if _phase_of(u) == ph]
        a, _ = PE.lpt_assign([(u.id, um[u.id]) for u in work], n)
        mine = [u for u in work if a[u.id] == i - 1]
        mine.sort(key=lambda u: (u.stage, u.kind != "base", u.params.get("lead", 0), u.params.get("spec", ""),
                                 u.params.get("season", 0), u.params.get("thr", 0.0), u.id))
        out += mine
    return out


def plan_estimate(cfg: dict, us: list, n: int) -> dict:
    """Wall minutes per part: overhead + opening gates + selection gates (every part waits for them) + its LPT work;
    the closing gates on the slowest part (the part finishing last runs them)."""
    um = unit_minutes(cfg, us)
    gates = [u for u in us if u.kind == "gate"]
    open_g = sum(um[u.id] for u in gates if u.stage <= LAST_OPENING_STAGE)
    mid_g = sum(um[u.id] for u in gates if u.id in SEL.values())
    close_g = sum(um[u.id] for u in gates if u.id in CLOSING)
    loads = []
    for ph in range(len(WORK_PHASES)):
        _, ld = PE.lpt_assign([(u.id, um[u.id]) for u in us if _phase_of(u) == ph], n)
        loads.append(ld)
    walls = [PART_OVERHEAD_MIN + open_g + mid_g + sum(ld[k] for ld in loads) for k in range(n)]
    k = int(np.argmax(walls))
    walls[k] += close_g
    walls = [round(x, 1) for x in walls]
    fits = [u for u in us if u.kind == "fit"]
    return {"parts": n, "part_minutes": walls, "max_part_minutes": max(walls), "runner_minutes": round(sum(walls), 0),
            "within_target": max(walls) <= PART_TARGET_MIN, "within_hard": max(walls) <= PART_HARD_MIN,
            "fit_units": len(fits), "fit_minutes": round(sum(um[u.id] for u in fits), 1),
            "unit_minutes_total": round(sum(um.values()), 1),
            "by_kind": {kk: round(sum(um[u.id] for u in us if u.kind == kk), 1) for kk in sorted({u.kind for u in us})},
            "rule": f"fit = {FIT_MIN_99} min x n_features / 99 (P4FG measured, incl. inner CV); overhead "
                    f"{PART_OVERHEAD_MIN} min per part (P4FG 3-9); part target {PART_TARGET_MIN}, hard {PART_HARD_MIN}"}


def choose_parts(cfg: dict, us: list, margin: float = 0.8) -> dict:
    """Smallest n whose slowest part is <= margin x 250 min (the P4FG rule, p4fg.choose_parts)."""
    for n in range(1, 41):
        e = plan_estimate(cfg, us, n)
        if e["max_part_minutes"] <= PART_TARGET_MIN * margin:
            return e
    raise ValueError("no part count meets the part target")


# ============================================================================ selection chain (pure)
def initial_state() -> dict:
    return {"groups": "", "spec": B0, "name": "Model1-B"}


def state_name(groups: str) -> str:
    return "Model1-B" if not groups else f"Model1-B+H-{canon(groups)}"


def chain_next(prev: dict, step: str, accept: bool) -> dict:
    """The current model is replaced only when the step is accepted (pre_registered.selection.rule)."""
    if not accept:
        return dict(prev)
    g = canon(prev["groups"] + step)
    return {"groups": g, "spec": STEP_SPEC[step], "name": state_name(g)}


def candidate_groups(prev: dict, step: str) -> str:
    return canon(prev["groups"] + step)


def resolve_step(prev: dict, step: str) -> tuple[str, str | None]:
    """(resolved spec, alias spec or None) of the step-b / step-c fits on top of the current model."""
    g = candidate_groups(prev, step)
    sp = "h" + g
    return sp, (HALL if sp == HALL else None)


def prev_gate(step: str) -> str | None:
    return {"a": None, "b": "sel-a", "c": "sel-b"}[step]


def current_state(ctx, gate: str | None) -> dict:
    if gate is None:
        return initial_state()
    return ctx.read_json(f"{OUT}/compare/{gate.replace('-', '_')}.json")["current_after"]


# ============================================================================ unit functions
def run_him(unit, ctx: Ctx) -> tuple[list[str], dict]:
    """Gold Himawari side table of one month (put-if-absent under table_v4_him/hid=<hid>/month=YYYY-MM/)."""
    from src.realtime import common as C
    cfg, y, m = ctx.cfg, unit.params["y"], unit.params["m"]
    t1 = time.time()
    pk, mk = ctx.him_key(y, m), ctx.him_key(y, m, "meta.json")
    have = ctx.store.list(ctx.him_key(y, m, ""))
    out = FG.out_dir("gold_him")
    if pk in have and mk in have:
        meta = json.loads(ctx.store.get(mk))
        if meta.get("hid") != ctx.hid or meta.get("violations", 1) != 0:
            raise RuntimeError(f"{mk}: unexpected meta {meta.get('hid')} / violations {meta.get('violations')}")
        FG.write_json(out / f"meta-{y}-{m:02d}.json", meta | {"reused": True})
        return [FG.rel(out / f"meta-{y}-{m:02d}.json")], {"reused": True, "rows": meta["rows"]}
    ok, why_gate = backfill_ok(ctx)
    if not ok:
        raise RuntimeError(f"{unit.id}: Himawari backfill gate refused: {why_gate['reason']}")
    gk = ctx.gold_key(y, m)
    gl = ctx.store.list(gk)
    if gk not in gl:
        raise RuntimeError(f"{unit.id}: {gk} missing (Gold table_v2 is reused, never built)")
    gp = ctx.gold_local() / f"season={y}" / f"month={m:02d}" / "part.parquet"
    ctx._download(gk, gl[gk], gp)
    keys = pd.read_parquet(gp, columns=HG.KEYS + ["prediction_time"])
    keys["t0"] = keys["t0"].astype("datetime64[ns, UTC]")
    keys["prediction_time"] = keys["prediction_time"].astype("datetime64[ns, UTC]")
    HG.assert_pt(keys)
    silver = silver_frame(ctx, HG.silver_days(y, m))
    unus = amend_cross_check(ctx, silver, y, m)
    df = HG.compute(keys[HG.KEYS], silver, cfg["p4h"])
    g2 = HG.g2_check(df, len(keys), cfg["p4h"])
    nan = HG.nan_share(df, cfg["p4h"])
    meta = {"table": "table_v4_him", "hid": ctx.hid, "sid": SID, "gold_id": ctx.gid,
            "prereg_sha_p4h": P4H.PREREG_SHA_P4H, "build_version": HG.BUILD_VERSION, "month": f"{y}-{m:02d}",
            "amendment_sha": PA.AMENDMENT_SHA, "amendment_id": PA.AMENDMENT_ID, "n_unusable_scans": len(unus),
            "unusable_scan_key_times": unus, "backfill_gate_path": why_gate.get("path"),
            "rows": int(len(df)), "b0_rows": int(len(keys)), "pixels": int(df["pixel_id"].nunique()),
            "t0": int(df["t0"].nunique()), "frames": sorted(int(x) for x in df["lead_min"].unique()),
            "silver_rows": int(len(silver)), "silver_scans": int(silver["scan_key_time"].nunique()) if len(silver) else 0,
            "rows_with_scan": int(df["him_scan_key_time"].notna().sum()), **g2, "nan_share": nan,
            "pt_rule": "t0 + 10 min (configs/model_v2.yaml:13 frames.issue_offset_min)", "note": NOT_FLOOD}
    if g2["violations"]:
        stop_file(ctx, f"STOP_G2-{y}-{m:02d}.json", meta)
        raise RuntimeError(f"G2 / structure violations in table_v4_him {y}-{m:02d}: {g2} (STOP, nothing written)")
    lp = ctx.him_local() / f"month={y:04d}-{m:02d}" / "part.parquet"
    PB.write_parquet(df, lp)
    FG.write_json(lp.with_name("meta.json"), meta)
    for name, k in (("part.parquet", pk), ("meta.json", mk)):
        try:
            ctx.store.put(k, (lp.parent / name).read_bytes())          # put-if-absent (identical bytes accepted)
        except C.ObjectConflict as e:
            raise RuntimeError(f"{k} exists with other bytes: never overwritten (stop and ask)") from e
    FG.write_json(out / f"meta-{y}-{m:02d}.json", meta)
    return [FG.rel(out / f"meta-{y}-{m:02d}.json")], {"rows": meta["rows"], "violations": 0,
                                                       "nan_share_max": max(v for v in nan.values() if v is not None),
                                                       "seconds": round(time.time() - t1, 1)}


def silver_frame(ctx: Ctx, days: list) -> pd.DataFrame:
    from src.ingestion.himawari_isatss import STAT_COLUMNS
    ls = ctx.store.list(SILVER_PREFIX)
    parts = []
    for d in days:
        k = f"{SILVER_PREFIX}date={d.isoformat()}/part.parquet"
        if k not in ls:
            continue
        p = FG.root() / "data" / "_scratch" / "p4h" / "silver" / f"sid={SID}" / f"date={d.isoformat()}.parquet"
        ctx._download(k, ls[k], p)
        parts.append(pd.read_parquet(p, columns=["pixel_id", "scan_key_time", "available_time", "lastmod_max",
                                              "n_objects"] + STAT_COLUMNS))
    return pd.concat(parts, ignore_index=True) if parts else pd.DataFrame()


def backfill_prefix() -> str:
    return f"{LAKE}runs/{BACKFILL_RUN['job']}/{BACKFILL_RUN['run_id']}/"


def backfill_ok(ctx) -> tuple[bool, dict]:
    """Full backfill gate (amend-check of THIS run required on the STOP_LATENCY path)."""
    return HG.backfill_gate(ctx.store, backfill_prefix(), SILVER_PREFIX, SID, ctx.cfg["p4h"],
                            amend_check=amend_result(ctx.store, ctx.job, ctx.run_id))


def amend_result(store, job: str, run_id: str) -> dict | None:
    """amend_latency.json of the committed amend-check unit of this run (read from R2 through its marker), or None."""
    from src.models import cloud_train as CT
    mk = CT.marker_key(job, run_id, "amend-check")
    if mk not in store.list(mk):
        return None
    outs = json.loads(store.get(mk)).get("outputs", {})
    k = [x for x in outs if x.endswith(AMEND_REL)]
    if len(k) != 1 or k[0] not in store.list(k[0]):
        return None
    return json.loads(store.get(k[0]))


def manifest_days(store) -> list[tuple[str, str]]:
    """(day, key) of every day manifest of the backfill sid, sorted by day."""
    out = []
    for k in store.list(MANIFEST_PREFIX):
        m = re.fullmatch(re.escape(MANIFEST_PREFIX) + r"date=(\d{4}-\d{2}-\d{2})/manifest\.parquet", k)
        if m:
            out.append((m.group(1), k))
    return sorted(out)


def amend_check_store(store, read=None) -> dict:
    """Amendment 1 on every day manifest (one day at a time): pre-registered rule on all used objects (as the backfill
    final unit), the acceptance rule on the objects of usable scans, and the unusable scan key times."""
    import io
    read = read or (lambda k: pd.read_parquet(io.BytesIO(store.get(k)),
                                              columns=["scan_key_time", "last_modified", "used"]))
    keys, lms, days = [], [], []
    for d, k in manifest_days(store):
        m = read(k)
        m = m[m["used"].astype(bool)]
        keys.append(PA._ns(m["scan_key_time"]))
        lms.append(PA._ns(m["last_modified"]))
        days.append(d)
    key = np.concatenate(keys) if keys else np.array([], "int64")
    lm = np.concatenate(lms) if lms else np.array([], "int64")
    lat = (lm - key) / PA.NS_MIN
    n = int(lat.size)
    allrule = {"n_used_objects": n, "n_gt20": int((lat > 20).sum()), "n_gt30": int((lat > 30).sum()),
               "share_gt20": round(float((lat > 20).mean()), 6) if n else 0.0,
               "max_min": round(float(lat.max()), 3) if n else None}
    allrule["pass"] = bool(allrule["n_gt30"] == 0 and (allrule["n_gt20"] / n if n else 0.0) <= PA.SHARE20_MAX)
    frame = pd.DataFrame({"scan_key_time": pd.to_datetime(key, utc=True), "last_modified": pd.to_datetime(lm, utc=True),
                          "used": True})
    acc = PA.acceptance(frame)
    bad = PA.unusable_from_manifest(frame)
    return {"amendment_id": PA.AMENDMENT_ID, "amendment_sha": PA.AMENDMENT_SHA, "sid": SID,
            "backfill_run": BACKFILL_RUN, "manifest_prefix": MANIFEST_PREFIX, "n_manifest_days": len(days),
            "first_day": days[0] if days else None, "last_day": days[-1] if days else None,
            "prereg_rule_all_used_objects": allrule, "acceptance_usable_scans": acc, "pass": acc["pass"],
            "n_unusable_scans": int(bad.size),
            "unusable_scan_key_times": [pd.Timestamp(x, tz="UTC").isoformat() for x in bad],
            "rule": "unusable scan = any of its 8 objects with LastModified - key_time > 30 min (amendment 1)",
            "note": NOT_FLOOD}


def amend_cross_check(ctx, silver: pd.DataFrame, y: int, m: int) -> list[str]:
    """The unusable scans of this Silver frame from lastmod_max must equal the amend-check list (from the manifests)
    restricted to the scans present in the frame; else STOP (no Gold). Returns the frame's unusable key times."""
    a = amend_result(ctx.store, ctx.job, ctx.run_id)
    if not a or a.get("pass") is not True:
        raise RuntimeError("amend-check missing or not passed (stop)")
    sil = HG.unusable_keys(silver)
    present = np.unique(PA._ns(silver["scan_key_time"])) if len(silver) else np.array([], "int64")
    man = np.array([pd.Timestamp(x).value for x in a["unusable_scan_key_times"]], "int64")
    man = np.intersect1d(man, present)
    if not np.array_equal(np.sort(sil), np.sort(man)):
        rec = {"month": f"{y}-{m:02d}", "silver_only": [str(pd.Timestamp(x, tz="UTC")) for x in np.setdiff1d(sil, man)],
               "manifest_only": [str(pd.Timestamp(x, tz="UTC")) for x in np.setdiff1d(man, sil)]}
        stop_file(ctx, f"STOP_AMEND_MISMATCH-{y}-{m:02d}.json", rec)
        raise RuntimeError(f"unusable scans Silver vs manifests differ in {y}-{m:02d}: {rec} (STOP)")
    return [pd.Timestamp(x, tz="UTC").isoformat() for x in np.sort(sil)]


def gate_amend_check(ctx) -> tuple[list[str], dict]:
    """Stage-0 unit `amend-check` (before any Gold unit, smoke and full run): writes amend_latency.json; if the
    acceptance rule fails -> STOP_AMEND.json under this run and the unit fails (no Gold)."""
    PA.load_amendment()                                # hash guard again at the moment of use
    rec = amend_check_store(ctx.store)
    p = FG.root() / AMEND_REL
    FG.write_json(p, rec)
    if not rec["pass"]:
        stop_file(ctx, "STOP_AMEND.json", {k: v for k, v in rec.items() if k != "unusable_scan_key_times"})
        raise RuntimeError(f"amendment 1 acceptance FAILED: {rec['acceptance_usable_scans']} (STOP, no Gold)")
    acc = rec["acceptance_usable_scans"]
    return [FG.rel(p)], {"pass": True, "n_unusable_scans": rec["n_unusable_scans"], "n_manifest_days":
                         rec["n_manifest_days"], "share_over_20": acc["share_over_20"], "n_over_30": acc["n_over_30"],
                         "amendment_sha": PA.AMENDMENT_SHA[:12]}


def run_fit(unit, ctx: Ctx) -> tuple[list[str], dict]:
    spec = unit.params["spec"]
    if spec not in ("sb", "sc"):
        if spec_groups(spec) is None and spec != B0:
            raise ValueError(f"spec {spec} is not part of P4H")
        return FG.run_fit(unit, ctx)
    step = spec[1]
    gate = prev_gate(step)
    prev = current_state(ctx, gate)
    resolved, alias = resolve_step(prev, step)
    s, L, thr = unit.params["season"], unit.params["lead"], unit.params["thr"]
    if alias:                                   # current = B0 + H-a + H-b: H-c candidate = the H-all fit
        info = {"unit": unit.id, "spec": spec, "alias": fit_id(alias, s, L, thr), "resolved_spec": resolved,
                "p4h_step": step, "p4h_groups": candidate_groups(prev, step), "resolved_from": gate,
                "heldout_season": s, "lead_min": L, "threshold": thr, "note": NOT_FLOOD}
        p = FG.out_dir("fit") / f"{unit.id}.json"
        FG.write_json(p, info)
        return [FG.rel(p)], {"alias": info["alias"]}
    u2 = PB.Unit(unit.id, unit.kind, unit.stage, unit.deps, {**unit.params, "spec": resolved})
    rels, met = FG.run_fit(u2, ctx)
    p = FG.out_dir("fit") / f"{unit.id}.json"
    info = json.loads(p.read_text(encoding="utf-8"))
    info |= {"p4h_step": step, "p4h_step_spec": spec, "p4h_groups": candidate_groups(prev, step),
             "resolved_from": gate}
    FG.write_json(p, info)
    return rels, met | {"resolved_spec": resolved}


def run_base(unit, ctx: Ctx) -> tuple[list[str], dict]:
    """P4FG run_base; full run: the rows must equal the source run's base rows (v1 (B) / persistence come from it)."""
    rels, met = FG.run_base(unit, ctx)
    if ctx.cfg.get("smoke"):
        return rels, met | {"source_equal": "not checked (smoke days)"}
    s, L = unit.params["season"], unit.params["lead"]
    r = f"reports/p4fg/base/s{s}_lead{L}.parquet"
    src, sha = ctx.source_get(r)
    a = pd.read_parquet(FG.root() / rels[0])
    b = pd.read_parquet(src)
    eq = list(a.columns) == list(b.columns) and len(a) == len(b) and a.reset_index(drop=True).equals(
        b.reset_index(drop=True))
    if not eq:
        stop_file(ctx, f"STOP_BASE-s{s}-lead{L}.json", {"ours": rels[0], "source": r, "source_sha256": sha})
        raise RuntimeError(f"{unit.id}: base rows differ from the source run {r} (STOP)")
    return rels, met | {"source_equal": True, "source_sha256": sha}


# ============================================================================ gates
def gate_preflight(ctx: Ctx) -> tuple[list[str], dict]:
    smoke = bool(ctx.cfg.get("smoke"))
    total = PD.bucket_total_bytes(ctx.store)
    own = sum(ctx.store.list(f"{HG.GOLD_PREFIX}hid={ctx.hid}/").values()) + \
        sum(ctx.store.list(f"{LAKE}runs/{ctx.job}/{ctx.run_id}/").values())
    proj = max(0.0, (R2_PROJECTED_GB["smoke_gold" if smoke else "gold"] +
                     R2_PROJECTED_GB["smoke_run" if smoke else "run"]) * 1e9 - own)
    ok_bf, bf = backfill_ok(ctx)
    city, ring, prec = PD.pixel_sets(ctx)
    rec = {"bucket_total_bytes": total, "projected_new_bytes": proj, "projected_total_gb": round((total + proj) / 1e9, 3),
           "max_total_gb": R2_MAX_TOTAL_GB, "backfill_gate": bf, "hid": ctx.hid, "sid": SID, "gold_id": ctx.gid,
           "nwp_id": PE.nwp_id(ctx.cfg), "city_pixels": len(city), "ring_pixels": len(ring), "ring": prec,
           "prereg_sha_p4h": P4H.PREREG_SHA_P4H, "prereg_sha_p4fg": FG.PREREG_SHA, "smoke": smoke}
    rec |= {"ok_budget": rec["projected_total_gb"] <= R2_MAX_TOTAL_GB, "ok_backfill": ok_bf}
    p = FG.out_dir() / "preflight.json"
    FG.write_json(p, rec)
    if not (rec["ok_budget"] and ok_bf):
        raise RuntimeError(f"preflight FAIL: budget {rec['ok_budget']}, backfill {bf.get('reason')}")
    return [FG.rel(p)], {"r2_total_gb": round(total / 1e9, 3), "projected_total_gb": rec["projected_total_gb"],
                         "hid": ctx.hid, "ok": True}


def gate_g2(ctx: Ctx) -> tuple[list[str], dict]:
    """P4D G2 of the reused Gold (partitions, violations, NaN shares, A1 equality) + set-B NWP NaN shares + every
    Himawari side-table partition of this run (G2 = 0, rows = B0 rows, NaN shares) + the set-B inner-CV label check."""
    from src.gold import build_table_v2 as BT2
    cfg = ctx.cfg
    rels, met = PD.gate_g2(ctx)
    ctx.fetch_nwp()
    out = FG.out_dir("g2")
    nan, him = [], []
    for y, mo in PE.nwp_months(cfg):
        mp = ctx.nwp_local() / f"season={y}" / f"month={mo:02d}" / "part.meta.json"
        if not mp.is_file():
            raise RuntimeError(f"G2 gate FAIL: set-B NWP partition {y}-{mo:02d} missing")
        d = json.loads(mp.read_text(encoding="utf-8"))
        nan.append({"partition": f"{y}-{mo:02d}", "rows": d["rows"], **d["nan_share"]})
    for y, mo in him_months(cfg):
        k = ctx.him_key(y, mo, "meta.json")
        if k not in ctx.store.list(k):
            raise RuntimeError(f"G2 gate FAIL: Himawari side table {y}-{mo:02d} missing")
        d = json.loads(ctx.store.get(k))
        if int(d["g2_violations"]) != 0 or int(d["violations"]) != 0 or int(d["rows"]) != int(d["b0_rows"]):
            raise RuntimeError(f"G2 gate FAIL: Himawari {y}-{mo:02d}: {d['g2_violations']} / {d['violations']}")
        him.append({"partition": f"{y}-{mo:02d}", "rows": d["rows"], "b0_rows": d["b0_rows"],
                    "rows_with_scan": d["rows_with_scan"], "g2_violations": d["g2_violations"], **d["nan_share"]})
    ycols = [FG.thr_col(t) for t in PD.thresholds(cfg)]
    sd = FG.smoke_days(cfg)
    labs = []
    for y, mo, part in PD.gold_parts(ctx):
        df = pd.read_parquet(part, columns=["season", "t0", "lead_min", "is_city"] + ycols)
        df = df[df["is_city"] == 1].drop(columns="is_city")
        if sd is not None:
            df = df[df["t0"].dt.tz_convert("UTC").dt.date.isin(sd)]
        df["train_month"] = BT2.is_training_month(cfg, y, mo)
        labs.append(df)
    lab = pd.concat(labs, ignore_index=True)
    lab["t0"] = lab["t0"].astype("datetime64[ns, UTC]")
    chk = FG.setb_label_check(cfg, lab)
    pd.DataFrame(nan).to_csv(out / "nwp_nan_share.csv", index=False)
    pd.DataFrame(him).to_csv(out / "him_nan_share.csv", index=False)
    pd.DataFrame(chk).to_csv(out / "set_b_inner_cv_check.csv", index=False)
    bad = [r for r in chk if not r["ok"]]
    if bad:
        raise RuntimeError(f"G2 gate FAIL: set-B inner CV has < 2 usable blocks for {bad[:3]}; no fit was started")
    return rels + [FG.rel(out / n) for n in ("nwp_nan_share.csv", "him_nan_share.csv", "set_b_inner_cv_check.csv")], \
        met | {"him_partitions": len(him), "him_g2_violations": 0, "set_b_inner_cv_ok": True}


def _fit_info(ctx, uid: str) -> dict:
    return ctx.read_json(f"{OUT}/fit/{uid}.json")


def gate_sel(ctx: Ctx, step: str) -> tuple[list[str], dict]:
    """P4G.5 accept_all (pre_registered.selection, identical to configs/model_p4fg.yaml:64-74) for the step's
    candidate (current + group) vs the current model; pooled over the frames of this run, IMERG Final months only
    (base rows role 'eval'; 2025-10 is 'secondary' and never used)."""
    cfg = ctx.cfg
    rule = prereg(cfg)["selection"]
    pt, hv = FG.primary(cfg), FG.heavy(cfg)
    prev = current_state(ctx, prev_gate(step))
    cand = STEP_SPEC[step]
    fs = folds(cfg)
    if step in "bc":                              # the candidate fits must have been resolved from the same state
        want, alias = resolve_step(prev, step)
        for s in fs:
            for L in leads(cfg):
                fi = _fit_info(ctx, fit_id(cand, s, L, pt))
                if fi.get("resolved_spec") != want:
                    raise RuntimeError(f"{fit_id(cand, s, L, pt)} resolved {fi.get('resolved_spec')} != {want}")
    cs = {s: cand for s in fs}
    ks = {s: prev["spec"] for s in fs}
    p25, p76, la, lb = [], [], [], []
    for L in leads(cfg):
        a, b = G.pooled(ctx, cs, L, pt), G.pooled(ctx, ks, L, pt)
        d = PE.paired(ctx, a, b, pt)
        p25.append({"lead_min": L, "logloss_diff": d["logloss_cal_diff"], "logloss_lo": d["logloss_lo"],
                    "logloss_hi": d["logloss_hi"], "csi_diff": d["csi_diff"], "csi_lo": d["csi_lo"],
                    "csi_hi": d["csi_hi"]})
        la.append(a)
        lb.append(b)
        a7, b7 = G.pooled(ctx, cs, L, hv), G.pooled(ctx, ks, L, hv)
        sa, sb = G._stats(a7, a7["yhat"]), G._stats(b7, b7["yhat"])
        p76.append({"lead_min": L, "pod_diff": sa["pod"] - sb["pod"], "csi_diff": sa["csi"] - sb["csi"],
                    "pod_new": sa["pod"], "csi_new": sa["csi"], "pod_cur": sb["pod"], "csi_cur": sb["csi"]})
    pl = PE._ll_pooled_frames(ctx, la, lb)
    v = G.accept_step(p25, pl, p76, rule)
    after = chain_next(prev, step, v["accept"])
    res = {"step": f"h_{step}", "gate": SEL[step], "candidate_spec": cand,
           "candidate_groups": candidate_groups(prev, step), "candidate_name": state_name(candidate_groups(prev, step)),
           "current_before": prev, "pooled_logloss": {k: pl[k] for k in ("diff", "lo", "hi")}, "per_frame_2p5": p25,
           "per_frame_7p6": p76, **v, "status": "accepted" if v["accept"] else "rejected", "current_after": after,
           "frames": leads(cfg), "folds": fs, "rule": rule, "smoke": bool(cfg.get("smoke")),
           "never_used_for_selection": prereg(cfg)["never_used_for_selection"], "note": NOT_FLOOD}
    if step == "a" and not cfg.get("smoke"):
        res["b0_reproduction"] = b0_reproduction(ctx)
    p = FG.out_dir("compare") / f"{SEL[step].replace('-', '_')}.json"
    FG.write_json(p, res)
    rels = [FG.rel(p)]
    if step == "c":
        rels.append(write_chain(ctx))
    return rels, {"step": f"h_{step}", "status": res["status"], "current_after": after["name"],
                  "pooled_logloss_hi": pl["hi"]}


def write_chain(ctx: Ctx) -> str:
    steps = [ctx.read_json(f"{OUT}/compare/{SEL[x].replace('-', '_')}.json") for x in "abc"]
    fin = steps[-1]["current_after"]
    obj = {"model_p4h": fin["name"], "model_p4h_groups": fin["groups"],
           "model_p4h_specs": {str(s): fin["spec"] for s in folds(ctx.cfg)},
           "steps": {s["step"]: s["status"] for s in steps}, "order": prereg(ctx.cfg)["selection"]["order"],
           "model_if_none_accepted": prereg(ctx.cfg)["selection"]["model_if_none_accepted"],
           "smoke": bool(ctx.cfg.get("smoke")), "note": NOT_FLOOD}
    p = FG.out_dir("compare") / "selection_chain.json"
    FG.write_json(p, obj)
    return FG.rel(p)


def b0_reproduction(ctx: Ctx) -> dict:
    """Report only: our B0 fits vs the source run's B0 fits (median rounds, Platt, cut, max |p_raw diff|)."""
    rows = []
    for s in folds(ctx.cfg):
        for L in leads(ctx.cfg):
            for t in thresholds(ctx.cfg):
                uid = fit_id(B0, s, L, t)
                a = _fit_info(ctx, uid)
                try:
                    bp, _ = ctx.source_get(f"reports/p4fg/fit/{uid}.json")
                    op, _ = ctx.source_get(f"reports/p4fg/oof/{uid}.parquet")
                except FileNotFoundError as e:
                    rows.append({"unit": uid, "error": str(e)})
                    continue
                b = json.loads(bp.read_text(encoding="utf-8"))
                # multi-part runs: the B0 fit may have run in another part -> its OOF is only on R2 (as fold_pred)
                r = f"{OUT}/oof/{uid}.parquet"
                if not (FG.root() / r).is_file():
                    ctx.fetch_run_files(r)
                oa = pd.read_parquet(FG.root() / r)
                ob = pd.read_parquet(op)
                j = oa.merge(ob, on=["pixel_id", "t0"], suffixes=("", "_src"))
                rows.append({"unit": uid, "median_rounds_equal": a["median_rounds"] == b["median_rounds"],
                             "platt_equal": a["platt"] == b["platt"], "cut_equal": a["cut"] == b["cut"],
                             "rows_equal": len(j) == len(oa) == len(ob),
                             "max_abs_p_raw_diff": float(np.abs(j["p_raw"] - j["p_raw_src"]).max()) if len(j) else None})
    ok = all(r.get("median_rounds_equal") and r.get("platt_equal") and r.get("cut_equal") and r.get("rows_equal")
             for r in rows)
    return {"identical": bool(rows) and ok, "fits": rows, "note": "report only (not a selection input)"}


# ---------------------------------------------------------------------------- parity (35 pre-registered items)
def effective_b0(ctx: Ctx, full: dict) -> dict:
    """Effective B0 configuration of the FULL run (load_cfg(smoke=False)) through the code path the fits use."""
    from src.gold import build_table_v2 as BT2
    feats = _ORIG["spec_features"](ctx, B0)
    us = units(full)
    rf = inspect.getsource(FG.run_fit)
    cvsrc = inspect.getsource(PE.cv_fit)
    pooled_src = inspect.getsource(G.pooled)
    city, ring, prec = PD.pixel_sets(ctx)
    months = [f"{y}-{m:02d}" for y, m in PE.nwp_months(full)]
    ev = full["evaluation"]
    return {
        "features": feats, "dataset": _ORIG["spec_def"](B0),
        "lgb": PE.lgb_params(full) | {"num_leaves": FG.DEFAULT_HP[0], "min_data_in_leaf": FG.DEFAULT_HP[1]},
        "inner_cv": {"max_rounds": int(full["inner_cv"]["max_rounds"]),
                     "early_stopping_rounds": int(full["inner_cv"]["early_stopping_rounds"]),
                     "buffer_days": int(full["inner_cv"]["buffer_days"])},
        "median_rule_code": "med = max(int(np.median(best)), 1)" in cvsrc and "PE.cv_fit(" in rf and
        "PE.refit(X, y, None, keep, cv[\"median\"]" in rf,
        "inner_cv_block": full["set_b"]["inner_cv_block"],
        "calibration": "platt" if 'PB.fit_calibrator("platt", ip, iy)' in rf else "other",
        "cut_rules": {str(k): v for k, v in ev["cut_rules"].items()},
        "heavy_rule": ev["heavy_rule"] if "primary(cfg)" in pooled_src and "nested" in pooled_src else "code?",
        "pixels": {k: prec.get(k) for k in ("rule", "city_pixels", "ring_pixels", "min_margin_px",
                                            "ring_pixels_truncated")} | {"city_n": len(city), "ring_n": len(ring)},
        "held_rule": "season == s & city" if "held = (meta[\"season\"].to_numpy() == s) & city" in rf else "other",
        "folds": folds(full), "months": months, "nwp_from": str(PE.nwp_from(full)),
        "train_month_2025_10": bool(BT2.is_training_month(full, 2025, 10)),
        "train_months_other": all(BT2.is_training_month(full, int(x[:4]), int(x[5:])) for x in months
                                  if x != "2025-10"),
        "frames": leads(full), "thresholds": thresholds(full),
        "b0_fit_plan": sorted(u.id for u in us if u.kind == "fit" and u.params["spec"] == B0),
        "gid": FG.gold_id(full), "nid": PE.nwp_id(full),
        "weights": "none" if ("PE.cv_fit(X, y, None," in rf and "PE.refit(X, y, None," in rf) else "other",
        "bootstrap": {"block": "local_day", "resamples": int(ev["bootstrap_resamples"]),
                      "ci_level": float(ev["ci_level"]), "seed": int(full["random_seed"])},
    }


def parity_rows(eff: dict, fits: list[dict], ref_pixels: dict, pr: dict) -> list[dict]:
    """35 rows in the order of pre_registered.source.parity.items; MATCH iff the effective value equals the source
    run value (18 fit JSONs fit-b15x500-* of b78c32e05627, its g2/pixels.json) and the pre-registered value."""
    bm, dt, sel = pr["base_model"], pr["data"], pr["selection"]
    one = lambda vals: vals[0] if vals and all(v == vals[0] for v in vals) else ("DIFFER", vals)  # noqa: E731
    lgbs = [f["lgb_params"] for f in fits]
    ref_lgb = one(lgbs)
    rows = []

    def add(item, e, r, p=None, ev=""):
        ok = e == r and (p is None or e == p)
        rows.append({"item": item, "effective_b0": e, "source_b78c32e05627": r,
                     **({"pre_registered": p} if p is not None else {}), "verdict": "MATCH" if ok else "MISMATCH",
                     "evidence": ev})
    fl = one([f["features"] for f in fits])
    add("features_count", len(eff["features"]), one([f["n_features"] for f in fits]), int(bm["n_features"]),
        "p4fg.spec_features(b15x500) vs fit JSON n_features (18) vs pre_registered.base_model.n_features")
    add("features_names_and_order", eff["features"], fl, list(bm["features"]), "element-wise, order included")
    bad = lambda f: [c for c in f if c.startswith(("nwp_conv_", "oracle_", HIM))]  # noqa: E731
    add("features_no_conv_no_oracle_no_himawari", bad(eff["features"]), bad(fl if isinstance(fl, list) else []), [],
        "no nwp_conv_ / oracle_ / him_ column in B0")
    lg = bm["lightgbm"]
    for k, item in (("learning_rate", "lgb_learning_rate"), ("num_leaves", "lgb_num_leaves"),
                    ("min_data_in_leaf", "lgb_min_data_in_leaf"), ("feature_fraction", "lgb_feature_fraction"),
                    ("bagging_fraction", "lgb_bagging_fraction"), ("bagging_freq", "lgb_bagging_freq"),
                    ("lambda_l2", "lgb_lambda_l2"), ("objective", "lgb_objective"), ("metric", "lgb_metric"),
                    ("seed", "lgb_seed"), ("deterministic", "lgb_deterministic"),
                    ("force_row_wise", "lgb_force_row_wise"), ("num_threads", "lgb_num_threads")):
        add(item, eff["lgb"].get(k), ref_lgb.get(k) if isinstance(ref_lgb, dict) else ref_lgb, lg.get(k),
            "PE.lgb_params(cfg) | hp vs fit JSON lgb_params (18) vs pre_registered.base_model.lightgbm")
    add("lgb_params_full_dict", eff["lgb"], ref_lgb, dict(lg), "whole dict (14 keys)")
    ic = {"max_rounds": int(bm["max_rounds"]), "early_stopping_rounds": int(bm["early_stopping_rounds"]),
          "buffer_days": int(bm["inner_cv"]["buffer_days"])}
    add("n_max_early_stopping_buffer", eff["inner_cv"],
        one([{k: f["inner_cv"][k] for k in ("max_rounds", "early_stopping_rounds", "buffer_days")} for f in fits]), ic,
        "cfg.inner_cv vs fit JSON inner_cv")
    med_ok = all(f["median_rounds"] == max(int(np.median([x["best_iteration"] for x in f["inner_folds"]
                                                           if x.get("used")])), 1) for f in fits)
    add("median_rounds_rule", bool(eff["median_rule_code"]), med_ok, True,
        "PE.cv_fit 'max(int(np.median(best)), 1)' + refit at cv['median']; recomputed on the 18 source fits")
    add("inner_cv_block_full_run", eff["inner_cv_block"], one([f["inner_cv"]["block"] for f in fits]),
        bm["inner_cv"]["block"], "cfg.set_b.inner_cv_block (full) vs fit JSON inner_cv.block")
    add("calibration", eff["calibration"], one([f["platt"]["method"] for f in fits]), "platt",
        "p4fg.run_fit fit_calibrator('platt') on the inner OOF vs fit JSON platt.method")
    rc = {}
    for f in fits:
        rc.setdefault(f"{float(f['threshold']):g}", set()).add(f["cut"]["rule"])
    rc = {k: (sorted(v)[0] if len(v) == 1 else sorted(v)) for k, v in rc.items()}
    add("cut_rule_per_threshold", eff["cut_rules"], rc, {str(k): v for k, v in bm["cut_rules"].items()},
        "cfg.evaluation.cut_rules vs fit JSON cut.rule per threshold")
    add("nested_7p6_rule", eff["heavy_rule"], "nested", bm["heavy_rule"],
        "p4fg_gates.pooled: 7.6 yhat &= Platt2.5(p_raw2.5) >= cut2.5 of the same spec and fold")
    add("training_pixels_city_ring_margin", eff["pixels"],
        {k: ref_pixels.get(k) for k in ("rule", "city_pixels", "ring_pixels", "min_margin_px", "ring_pixels_truncated")}
        | {"city_n": ref_pixels.get("city_pixels"), "ring_n": ref_pixels.get("ring_pixels")}, None,
        "PD.pixel_sets(ctx) vs g2/pixels.json of the source run")
    add("evaluation_pixels", eff["held_rule"], "season == s & city", None,
        f"p4fg.run_fit held mask; pre_registered {dt['evaluation_pixels']}; source held_rows "
        f"{sorted({f['held_rows'] for f in fits})}")
    add("folds_loso", eff["folds"], sorted({int(f["heldout_season"]) for f in fits}), [int(x) for x in dt["folds"]],
        "p4fg.folds vs fit JSON heldout_season")
    add("months_set_b_nwp_from", eff["months"], list(dt["months"]), None, f"PE.nwp_months (nwp_from {eff['nwp_from']})")
    lab_ok = (not eff["train_month_2025_10"]) and eff["train_months_other"]
    add("labels_imerg_final_2025_10_late_side_only", lab_ok, one([f["labels"] for f in fits]) ==
        "training: IMERG Final V07 rows only; held-out: IMERG Final (Late for 2025-10, secondary)", True,
        "BT2.is_training_month (2025-10 False) vs fit JSON labels")
    add("frames", eff["frames"], sorted({int(f["lead_min"]) for f in fits}), [int(x) for x in dt["frames_min"]],
        "leads(cfg) vs fit JSON lead_min")
    add("thresholds", eff["thresholds"], sorted({float(f["threshold"]) for f in fits}),
        [float(x) for x in dt["thresholds_mm_h"]], "thresholds(cfg) vs fit JSON threshold")
    add("b0_fit_plan_18", eff["b0_fit_plan"], sorted(f["unit"] for f in fits), None,
        "p4h units of spec b15x500 vs the source fit units")
    add("gold_gid", eff["gid"], pr["source"]["gold_id"], None, "p4d.gold_id(cfg) vs pre_registered.source.gold_id")
    add("nwp_nid", eff["nid"], pr["source"]["nwp_id"], None, "p4e.nwp_id(cfg) vs pre_registered.source.nwp_id")
    add("class_weighting_sampling_none", eff["weights"], "none", bm["weighting"] if bm["sampling"] == "none" else "x",
        "p4fg.run_fit cv_fit / refit with w = None; no downsampling")
    b = sel["bootstrap"]
    add("bootstrap_unit_reps_ci_seed", eff["bootstrap"], {"block": b["block"], "resamples": int(b["resamples"]),
                                                          "ci_level": float(b["ci_level"]), "seed": int(b["seed"])},
        None, "cfg.evaluation (full) vs pre_registered.selection.bootstrap; 'day' column of PD.base_rows = local day")
    names = [r["item"] for r in rows]
    if names != list(pr["source"]["parity"]["items"]):
        raise RuntimeError(f"parity items differ from the pre-registered list: {names}")
    return rows


def gate_parity(ctx: Ctx) -> tuple[list[str], dict]:
    """B0 of this job vs the P4FG source run on the 35 pre-registered items; any MISMATCH -> STOP_PARITY.json."""
    full = parity_cfg()
    eff = effective_b0(ctx, full)
    fits, shas = [], {}
    for uid in eff["b0_fit_plan"]:
        p, sha = ctx.source_get(f"reports/p4fg/fit/{uid}.json")
        fits.append(json.loads(p.read_text(encoding="utf-8")))
        shas[uid] = sha
    pp, shas["g2/pixels.json"] = ctx.source_get("reports/p4fg/g2/pixels.json")
    rows = parity_rows(eff, fits, json.loads(pp.read_text(encoding="utf-8")), prereg(ctx.cfg))
    n_ok = sum(r["verdict"] == "MATCH" for r in rows)
    res = {"reference": prereg(ctx.cfg)["source"]["parity"]["reference"], "match": n_ok, "items": len(rows),
           "result": f"{n_ok}/{len(rows)}", "pass": n_ok == len(rows), "rows": rows, "source_sha256": shas,
           "smoke": bool(ctx.cfg.get("smoke")), "effective_config": "load_cfg(smoke=False) (the full run's)"}
    p = FG.out_dir() / "parity_check.json"
    FG.write_json(p, res)
    if not res["pass"]:
        stop_file(ctx, "STOP_PARITY.json", {k: res[k] for k in ("result", "reference")} |
                  {"mismatch": [r for r in rows if r["verdict"] != "MATCH"]})
        raise RuntimeError(f"PARITY MISMATCH {res['result']} (STOP_PARITY.json written; no Himawari fit runs)")
    return [FG.rel(p)], {"parity": res["result"], "pass": True}


def parity_cfg() -> dict:
    return load_cfg(smoke=False)


# ---------------------------------------------------------------------------- report gates
def stage_v1b(ctx: Ctx) -> dict:
    """v1 (B) fold predictions of the P4FG source run (read-only, no refit) placed where p4fg_gates.pooled reads them."""
    shas = {}
    for s in folds(ctx.cfg):
        for L in leads(ctx.cfg):
            for t in thresholds(ctx.cfg):
                uid = fit_id("v1b", s, L, t)
                for sub, ext in (("fit", "json"), ("oof", "parquet")):
                    dst = FG.root() / OUT / sub / f"{uid}.{ext}"
                    _, shas[f"{sub}/{uid}.{ext}"] = ctx.source_get(f"reports/p4fg/{sub}/{uid}.{ext}", dst)
    return shas


def model_specs(ctx: Ctx) -> tuple[dict, str]:
    fin = ctx.read_json(f"{OUT}/compare/selection_chain.json")
    sp = {n: {s: v for s in folds(ctx.cfg)} for n, v in NAMES.items()}
    sp["P4H"] = {int(s): v for s, v in fin["model_p4h_specs"].items()}
    return sp, fin["model_p4h"]


def gate_cmp(ctx: Ctx) -> tuple[list[str], dict]:
    from src.models import metrics as M
    cfg = ctx.cfg
    shas = {"v1b": stage_v1b(ctx)}
    specs, final = model_specs(ctx)
    pt, hv = FG.primary(cfg), FG.heavy(cfg)
    rows = []
    for t in (pt, hv):
        for L in leads(cfg):
            ref = G.pooled(ctx, specs["v1B"], L, t)
            m1b = G.pooled(ctx, specs["Model1-B"], L, t)
            for n in ("v1B", "Model1-B", "H-a", "H-b", "H-c", "H-all"):
                j = ref if n == "v1B" else (m1b if n == "Model1-B" else G.pooled(ctx, specs[n], L, t))
                r = {"model": n, "spec": specs[n][folds(cfg)[0]], "is_model_p4h": specs[n] == specs["P4H"],
                     "threshold": t, "lead_min": L, **{k: v for k, v in PE.metric_ci(ctx, j, t).items() if k in (
                         "logloss_cal", "bss_cal", "csi", "pod", "far", "bias", "ece_cal", "csi_lo", "csi_hi")}}
                for nm, other in (("v1B", ref), ("Model1-B", m1b)):
                    if n != nm and not (n == "v1B"):
                        d = PE.paired(ctx, j, other, t)
                        r |= {f"dlogloss_vs_{nm}": d["logloss_cal_diff"], f"dlogloss_lo_vs_{nm}": d["logloss_lo"],
                              f"dlogloss_hi_vs_{nm}": d["logloss_hi"], f"dcsi_vs_{nm}": d["csi_diff"],
                              f"dcsi_lo_vs_{nm}": d["csi_lo"], f"dcsi_hi_vs_{nm}": d["csi_hi"]}
                rows.append(r)
            yp = np.nan_to_num(ref["pers"].to_numpy("float64"), nan=-1.0) >= t
            sc = M.scores(**M.contingency(ref["y"].to_numpy(bool), yp))
            rows.append({"model": "persistence", "threshold": t, "lead_min": L, "csi": float(sc["csi"]),
                         "pod": float(sc["pod"]), "far": float(sc["far"]), "bias": float(sc["bias"])})
    tab = pd.DataFrame(rows)
    tab["display_name"] = [display(cfg, m) for m in tab["model"]]
    op, shas["oracle_b.csv"] = ctx.source_get("reports/p4fg/oracle/oracle_b.csv")
    gap = oracle_gap(tab, pd.read_csv(op), bool(cfg.get("smoke")))
    sh = G.shadow_for_model2(ctx, specs, "P4H")
    out = FG.out_dir("compare")
    tab.to_csv(out / "comparison_table.csv", index=False)
    gap.to_csv(out / "oracle_gap.csv", index=False)
    chain = ctx.read_json(f"{OUT}/compare/selection_chain.json")
    summ = {"selection_chain": chain, "model_p4h": final, "shadow_gate_model_p4h_vs_v1B": sh,
            "source_run": prereg(cfg)["source"]["base_run"], "source_sha256": shas, "smoke": bool(cfg.get("smoke")),
            "report_only": prereg(cfg)["report_only"], "note": NOT_FLOOD}
    FG.write_json(out / "selection.json", summ)
    return [FG.rel(out / n) for n in ("comparison_table.csv", "oracle_gap.csv", "selection.json")], {
        "model_p4h": final, "shadow_gate_pass": sh["pass"], "steps": chain["steps"]}


def oracle_gap(tab: pd.DataFrame, ob: pd.DataFrame, smoke: bool) -> pd.DataFrame:
    """Per model, threshold and frame: CSI of the source run's Oracle B minus the model's CSI, and the share of the
    Model 1-B -> Oracle B CSI gap closed by the model (report only; Oracle B is never refitted)."""
    rows = []
    for _, r in tab[tab["model"] != "persistence"].iterrows():
        o = ob[(ob["threshold"] == r["threshold"]) & (ob["lead_min"] == r["lead_min"])]
        if not len(o):
            continue
        o = o.iloc[0]
        m1 = tab[(tab["model"] == "Model1-B") & (tab["threshold"] == r["threshold"]) &
                 (tab["lead_min"] == r["lead_min"])]["csi"].iloc[0]
        den = o["csi_oracle_b"] - m1
        rows.append({"model": r["model"], "threshold": r["threshold"], "lead_min": r["lead_min"], "csi": r["csi"],
                     "csi_oracle_b": o["csi_oracle_b"], "oracle_gap_csi": o["csi_oracle_b"] - r["csi"],
                     "gap_closed_vs_model1b": (r["csi"] - m1) / den if abs(den) > 1e-12 else None,
                     "remaining_share": (1 - o["csi_oracle_b"]) / (1 - r["csi"]) if r["csi"] < 1 else None,
                     "oracle": True, "smoke_not_comparable": smoke})
    return pd.DataFrame(rows)


def gate_fss(ctx: Ctx) -> tuple[list[str], dict]:
    cfg, ev = ctx.cfg, ctx.cfg["evaluation"]
    n, seed, level = int(ev["bootstrap_resamples"]), int(cfg["random_seed"]), float(ev["ci_level"])
    stage_v1b(ctx)
    specs, _ = model_specs(ctx)
    hv = FG.heavy(cfg)
    rows = []
    for name in ("v1B", "Model1-B", "H-a", "H-b", "H-c", "H-all"):
        for L in leads(cfg):
            j = G.pooled(ctx, specs[name], L, hv)
            obs = j["y"].to_numpy(bool)
            rows += G._fss_rows(j, obs, j["yhat"].to_numpy(bool), (3, 5), n, seed, level, model=name, lead_min=L,
                                threshold=hv)
            if name == "v1B":
                rows += G._fss_rows(j, obs, np.nan_to_num(j["pers"].to_numpy("float64"), nan=-1.0) >= hv, (3, 5), n,
                                    seed, level, model="persistence", lead_min=L, threshold=hv)
    out = FG.out_dir("fss")
    t = pd.DataFrame(rows)
    t["note"] = NOT_FLOOD
    t.to_csv(out / "fss_models.csv", index=False)
    return [FG.rel(out / "fss_models.csv")], {"rows": int(len(t))}


def display(cfg: dict, name: str) -> str:
    dn = cfg["p4h"].get("display_names", {})
    return {"Model1-B": dn.get("m1b", name), "H-a": dn.get("h_a", name), "H-b": dn.get("h_b", name),
            "H-c": dn.get("h_c", name), "H-all": dn.get("h_all", name)}.get(name, name)


def gate_figs(ctx: Ctx) -> tuple[list[str], dict]:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    tab = _local_csv(ctx, f"{OUT}/compare/comparison_table.csv")
    out = FG.out_dir("figs")
    names = ["v1B", "Model1-B", "H-a", "H-b", "H-c", "H-all", "persistence"]
    ths = sorted(tab["threshold"].unique())
    fig, axes = plt.subplots(1, len(ths), figsize=(6 * len(ths), 4), squeeze=False)
    for ax, t in zip(axes[0], ths):
        s = tab[tab["threshold"] == t]
        ls_ = sorted(s["lead_min"].unique())
        w = 0.8 / len(names)
        for k, n in enumerate(names):
            v = [s[(s["model"] == n) & (s["lead_min"] == L)]["csi"].mean() for L in ls_]
            ax.bar(np.arange(len(ls_)) + k * w, v, w, label=display(ctx.cfg, n))
        ax.set_xticks(np.arange(len(ls_)) + 0.4 - w / 2, [f"F{L}" for L in ls_])
        ax.set_title(f"CSI {t:g} mm/h")
        ax.set_xlabel("Khung dự báo (phút)")
        ax.set_ylabel("CSI")
    axes[0][0].legend(fontsize=7)
    fig.tight_layout()
    fig.savefig(out / "csi_models.png", dpi=110)
    plt.close(fig)
    steps = [ctx.read_json(f"{OUT}/compare/{SEL[x].replace('-', '_')}.json") for x in "abc"]
    fig, ax = plt.subplots(figsize=(6, 3.5))
    for k, s in enumerate(steps):
        pl = s["pooled_logloss"]
        ax.errorbar([k], [pl["diff"]], yerr=[[pl["diff"] - pl["lo"]], [pl["hi"] - pl["diff"]]], fmt="o",
                    color="tab:green" if s["accept"] else "tab:red")
    ax.axhline(0, color="k", lw=0.8)
    ax.set_xticks(range(len(steps)), [f"{s['step']} ({s['status']})" for s in steps])
    ax.set_ylabel("Δ log-loss 2,5 (ứng viên − hiện tại), CI90")
    fig.tight_layout()
    fig.savefig(out / "selection_steps.png", dpi=110)
    plt.close(fig)
    return [FG.rel(out / "csi_models.png"), FG.rel(out / "selection_steps.png")], {"figures": 2}


def _local_csv(ctx, r: str) -> pd.DataFrame:
    if not (FG.root() / r).is_file():
        ctx.fetch_run_files(r)
    return pd.read_csv(FG.root() / r)


def gate_compare_done(ctx: Ctx) -> tuple[list[str], dict]:
    tab = _local_csv(ctx, f"{OUT}/compare/comparison_table.csv")
    fs = _local_csv(ctx, f"{OUT}/fss/fss_models.csv")
    piv = fs.pivot_table(index=["model", "threshold", "lead_min"], columns="size", values="fss").reset_index()
    piv.columns = [c if c in ("model", "threshold", "lead_min") else f"fss_{c}" for c in piv.columns]
    full = tab.merge(piv, on=["model", "threshold", "lead_min"], how="left")
    out = FG.out_dir("compare")
    full.to_csv(out / "comparison_table_full.csv", index=False)
    sel = ctx.read_json(f"{OUT}/compare/selection.json")
    par = ctx.read_json(f"{OUT}/parity_check.json")
    summ = {"job": ctx.job, "run_id": ctx.run_id, "gold_id": ctx.gid, "nwp_id": PE.nwp_id(ctx.cfg), "hid": ctx.hid,
            "sid": SID, "prereg_sha_p4h": P4H.PREREG_SHA_P4H, "prereg_sha_p4fg": FG.PREREG_SHA,
            "smoke": bool(ctx.cfg.get("smoke")), "parity": par["result"], "model_p4h": sel["model_p4h"],
            "steps": sel["selection_chain"]["steps"],
            "shadow_gate_model_p4h_vs_v1B": {k: sel["shadow_gate_model_p4h_vs_v1B"].get(k) for k in ("pass", "complete")},
            "stage": "P4H comparison + selection complete (stop point H4: hub review)", "note": NOT_FLOOD}
    FG.write_json(out / "compare_summary.json", summ)
    return [FG.rel(out / "comparison_table_full.csv"), FG.rel(out / "compare_summary.json")], {
        "compare_complete": True, "model_p4h": sel["model_p4h"], "parity": par["result"]}


GATES = {"amend-check": gate_amend_check, "preflight": gate_preflight, "parity": gate_parity, "g2": gate_g2, "sel-a": lambda c: gate_sel(c, "a"),
         "sel-b": lambda c: gate_sel(c, "b"), "sel-c": lambda c: gate_sel(c, "c"), "cmp": gate_cmp, "fss": gate_fss,
         "figs": gate_figs, "compare-done": gate_compare_done}


def run_unit(unit, ctx: Ctx) -> tuple[list[str], dict]:
    t1 = time.time()
    with patched():
        if unit.kind == "gate":
            rels, met = GATES[unit.id](ctx)
        elif unit.kind == "fit":
            rels, met = run_fit(unit, ctx)
        elif unit.kind in ("feat", "nwp"):
            rels, met = FG.run_reuse(unit, ctx)
        elif unit.kind == "him":
            rels, met = run_him(unit, ctx)
        elif unit.kind == "base":
            rels, met = run_base(unit, ctx)
        else:
            raise ValueError(unit.kind)
    return rels, {**met, "seconds": round(time.time() - t1, 1)}
