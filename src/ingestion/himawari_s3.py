"""P4H H2 — anonymous read-only HTTPS client for the NOAA Open Data bucket noaa-himawari9 (S3 ListObjectsV2 XML + GET).

Politeness / robustness (TASK P4H H2): strictly sequential, one requests.Session, at least `min_interval_s` between
request starts; a failed request (exception, or HTTP status other than 200) is retried once after 60 s; a request
that still fails counts as one HTTP error; after 5 consecutive HTTP errors HttpStop is raised (the job writes a STOP
file and exits). Every request is timed (seconds, bytes) for the timing summary. No credentials, no signing.
"""
from __future__ import annotations

import hashlib
import time
import xml.etree.ElementTree as ET
from datetime import datetime
from urllib.parse import quote

from src.ingestion import himawari_isatss as I

NS = "{http://s3.amazonaws.com/doc/2006-03-01/}"
USER_AGENT = "hanoi-flood-lakehouse-research/0.1 (non-commercial thesis prototype; NOAA Open Data)"
MAX_CONSECUTIVE_ERRORS = 5
RETRY_WAIT_S = 60.0


class HttpStop(RuntimeError):
    """5 consecutive HTTP errors: stop the source (TASK P4H H2, CLAUDE.md §5.6)."""


class HttpError(RuntimeError):
    pass


def parse_list_xml(body: bytes) -> dict:
    root = ET.fromstring(body)

    def t(el, name):
        x = el.find(NS + name)
        return None if x is None else x.text
    contents = [{"key": t(c, "Key"), "size": int(t(c, "Size")), "etag": (t(c, "ETag") or "").strip('"'),
                 "last_modified": t(c, "LastModified")} for c in root.findall(NS + "Contents")]
    prefixes = [t(p, "Prefix") for p in root.findall(NS + "CommonPrefixes")]
    return {"contents": contents, "prefixes": prefixes, "truncated": (t(root, "IsTruncated") or "false") == "true",
            "token": t(root, "NextContinuationToken")}


def parse_lm(s: str) -> datetime:
    return datetime.fromisoformat(s.replace("Z", "+00:00"))


class Client:
    def __init__(self, session=None, base: str = I.BUCKET_URL, min_interval_s: float = 0.05, sleep=time.sleep,
                 clock=time.monotonic, retry_wait_s: float = RETRY_WAIT_S, timeout_s: float = 60.0):
        if session is None:
            import requests
            session = requests.Session()
            session.headers["User-Agent"] = USER_AGENT
        self.s, self.base, self.min_interval_s = session, base.rstrip("/"), float(min_interval_s)
        self.sleep, self.clock, self.retry_wait_s, self.timeout_s = sleep, clock, float(retry_wait_s), timeout_s
        self.last = None
        self.consecutive_errors = 0
        self.log = {"get": [], "list": [], "errors": [], "retries": 0, "requests": 0}

    def _pace(self) -> None:
        if self.last is not None:
            gap = self.clock() - self.last
            if gap < self.min_interval_s:
                self.sleep(self.min_interval_s - gap)
        self.last = self.clock()

    def _once(self, url: str, params: dict | None):
        self._pace()
        self.log["requests"] += 1
        t0 = time.perf_counter()
        r = self.s.get(url, params=params, timeout=self.timeout_s)
        if r.status_code != 200:
            raise HttpError(f"HTTP {r.status_code} for {url}")
        body = r.content
        return body, time.perf_counter() - t0

    def request(self, url: str, params: dict | None = None, kind: str = "get") -> bytes:
        try:
            body, sec = self._once(url, params)
        except Exception as e1:                                    # noqa: BLE001 - one retry after 60 s
            self.log["retries"] += 1
            self.sleep(self.retry_wait_s)
            try:
                body, sec = self._once(url, params)
            except Exception as e2:                                # noqa: BLE001
                self.consecutive_errors += 1
                self.log["errors"].append({"url": url.replace(self.base, ""), "first": repr(e1)[:160],
                                           "second": repr(e2)[:160]})
                if self.consecutive_errors >= MAX_CONSECUTIVE_ERRORS:
                    raise HttpStop(f"{self.consecutive_errors} consecutive HTTP errors; last: {e2!r}"[:300]) from e2
                raise HttpError(repr(e2)[:300]) from e2
        self.consecutive_errors = 0
        self.log[kind].append([round(sec, 4), len(body)])
        return body

    def list(self, prefix: str, delimiter: str | None = None) -> dict:
        """All pages of ListObjectsV2 for a prefix: {"contents": [...], "prefixes": [...], "pages": n}."""
        out, token, pages = {"contents": [], "prefixes": []}, None, 0
        while True:
            params = {"list-type": "2", "prefix": prefix}
            if delimiter:
                params["delimiter"] = delimiter
            if token:
                params["continuation-token"] = token
            p = parse_list_xml(self.request(self.base + "/", params, kind="list"))
            pages += 1
            out["contents"] += p["contents"]
            out["prefixes"] += p["prefixes"]
            if not p["truncated"]:
                return {**out, "pages": pages}
            token = p["token"]

    def get(self, key: str) -> tuple[bytes, str]:
        body = self.request(f"{self.base}/{quote(key)}", None, kind="get")
        return body, hashlib.sha256(body).hexdigest()


# ---------------------------------------------------------------------------------------------- scan selection
def day_prefix(day: str) -> str:
    return f"{I.PRODUCT}/{day[0:4]}/{day[5:7]}/{day[8:10]}/"


def scan_folders(client: Client, day: str) -> list[str]:
    """HHMM folders of the day on the 10-minute grid (other folders hold 2.5-minute sector scans)."""
    pre = day_prefix(day)
    got = client.list(pre, delimiter="/")
    hhmm = sorted({p[len(pre):].strip("/") for p in got["prefixes"]})
    return [h for h in hhmm if len(h) == 4 and h.isdigit() and int(h[2:]) % 10 == 0]


def select_scan_objects(contents: list[dict], key_time: datetime) -> tuple[dict, list[str]]:
    """{(channel, tile): object} for C13 / C08 x T016 / T017 / T026 / T027 at 2 km (resolution 020) whose s-time equals
    the folder time; duplicates (re-processed c-time) -> the object with the earliest LastModified, noted."""
    sel, notes = {}, []
    want_ch = set(I.CHANNELS.values())
    for o in contents:
        k = I.parse_key(o["key"])
        if not k or k["res"] != "020" or k["channel"] not in want_ch or k["tile"] not in I.TILES:
            continue
        if k["s_time"].replace(second=0) != key_time:
            notes.append(f"s-time {k['s_time']:%H%M%S} != folder {key_time:%H%M} for {o['key'].rsplit('/', 1)[-1]}")
            continue
        o = {**o, "channel": k["channel"], "tile": k["tile"], "lm": parse_lm(o["last_modified"])}
        kk = (k["channel"], k["tile"])
        if kk in sel:
            notes.append(f"duplicate {kk[0]}-{kk[1]}")
            if o["lm"] >= sel[kk]["lm"]:
                continue
        sel[kk] = o
    return sel, notes


def list_scan(client: Client, day: str, hhmm: str, key_time: datetime) -> tuple[dict, list[str]]:
    """Two narrow listings (C13 and C08 tiles of resolution 020); if a band's narrow prefix is empty (other bit-depth
    code in the name), one full listing of the 020 objects of the folder."""
    pre = f"{day_prefix(day)}{hhmm}/"
    contents = []
    for code in ("B12-M1C13", "B11-M1C08"):
        contents += client.list(f"{pre}OR_HFD-020-{code}-T0")["contents"]
    sel, notes = select_scan_objects(contents, key_time)
    if {ch for ch, _ in sel} != set(I.CHANNELS.values()):
        sel, notes = select_scan_objects(client.list(f"{pre}OR_HFD-020-")["contents"], key_time)
        notes.append("fallback_full_folder_listing")
    return sel, notes
