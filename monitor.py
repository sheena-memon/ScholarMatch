#!/usr/bin/env python3
"""Official-source monitoring for ScholarMatch PK.

Reads the official/application URLs in scholarships.json, fetches each page,
fingerprints its normalised text and compares it with the last human-reviewed
fingerprint. It writes a readable report and a small state file.

IMPORTANT: this script never edits scholarships.json. A changed page only
means "a person should look at it". It does not mean a deadline or an
eligibility rule changed, and a reachable page does not mean a scholarship is
open. Uses only the Python standard library.

Usage:
    python monitor.py                        # run all checks
    python monitor.py --acknowledge all      # mark current page versions as reviewed
    python monitor.py --acknowledge <id>     # mark one scholarship's pages as reviewed
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import socket
import sys
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from datetime import date, datetime, timezone
from html.parser import HTMLParser
from pathlib import Path
from typing import Callable

ROOT = Path(__file__).parent
DATA_PATH = ROOT / "scholarships.json"
STATE_PATH = ROOT / "monitoring" / "source_state.json"
REPORT_PATH = ROOT / "monitoring" / "report.md"
ISSUE_PATH = ROOT / "monitoring" / "issue_body.md"

USER_AGENT = "ScholarMatchPK-SourceMonitor/1.0 (weekly check of official scholarship pages)"
MAX_BYTES = 5_000_000
MIN_TEXT_CHARS = 200
SKIP_TAGS = {"script", "style", "noscript", "template", "svg"}

RESULT_LABEL = {
    "baseline_created": "Baseline recorded (first check)",
    "unchanged": "No change since last review",
    "changed": "Changed since last review",
    "failed": "Could not be checked",
    "reviewed": "Reviewed (no change pending)",
}


# ------------------------------------------------------------------ fetching

@dataclass
class FetchResult:
    ok: bool
    status: int | None = None
    final_url: str = ""
    content_type: str = ""
    body: bytes = b""
    etag: str = ""
    last_modified: str = ""
    error: str = ""


def fetch(url: str, timeout: int = 30, retries: int = 2, pause: float = 3.0) -> FetchResult:
    """Download a page. Never raises; failures come back as ok=False."""
    last_error = "unknown error"
    for attempt in range(retries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "text/html,application/pdf,*/*;q=0.8"})
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                body = resp.read(MAX_BYTES + 1)
                if len(body) > MAX_BYTES:
                    return FetchResult(False, resp.status, resp.geturl(), error=f"page larger than {MAX_BYTES // 1_000_000} MB")
                return FetchResult(True, resp.status, resp.geturl(), resp.headers.get("Content-Type", ""), body,
                                   resp.headers.get("ETag", ""), resp.headers.get("Last-Modified", ""))
        except urllib.error.HTTPError as exc:
            last_error = f"HTTP {exc.code} {exc.reason}"
            if exc.code in (400, 401, 403, 404, 410):  # retrying will not help
                return FetchResult(False, exc.code, error=last_error)
        except (urllib.error.URLError, socket.timeout, TimeoutError, ConnectionError, OSError) as exc:
            last_error = f"{type(exc).__name__}: {getattr(exc, 'reason', exc)}"
        except Exception as exc:  # pragma: no cover - defensive
            last_error = f"{type(exc).__name__}: {exc}"
        if attempt < retries - 1:
            time.sleep(pause)
    return FetchResult(False, error=last_error)


# --------------------------------------------------------------- fingerprint

class _TextExtractor(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self._skip = 0

    def handle_starttag(self, tag, attrs):
        if tag in SKIP_TAGS:
            self._skip += 1

    def handle_endtag(self, tag):
        if tag in SKIP_TAGS and self._skip:
            self._skip -= 1

    def handle_data(self, data):
        if not self._skip:
            self.parts.append(data)


def normalise_text(text: str) -> str:
    """Collapse whitespace and case so cosmetic differences do not count."""
    return " ".join(text.split()).casefold()


def extract_text(body: bytes, content_type: str = "") -> str:
    charset = "utf-8"
    if "charset=" in content_type.lower():
        charset = content_type.lower().split("charset=")[-1].split(";")[0].strip() or "utf-8"
    try:
        html = body.decode(charset, errors="replace")
    except LookupError:
        html = body.decode("utf-8", errors="replace")
    parser = _TextExtractor()
    try:
        parser.feed(html)
        parser.close()
    except Exception:  # malformed HTML: use whatever was parsed
        pass
    return normalise_text(" ".join(parser.parts))


def fingerprint(fr: FetchResult) -> dict:
    """Return {'hash', 'kind', 'text_length', 'warning'} for a fetched page."""
    ctype = fr.content_type.lower()
    looks_html = "html" in ctype or "xml" in ctype or fr.body.lstrip()[:15].lower().startswith((b"<!doctype", b"<html"))
    if looks_html:
        text = extract_text(fr.body, fr.content_type)
        warning = ""
        if len(text) < MIN_TEXT_CHARS:
            warning = "Very little text found; the page may load its content with JavaScript, so change detection is unreliable."
        return {"hash": hashlib.sha256(text.encode("utf-8")).hexdigest(), "kind": "html", "text_length": len(text), "warning": warning}
    return {"hash": hashlib.sha256(fr.body).hexdigest(), "kind": "file", "text_length": 0, "warning": ""}


# -------------------------------------------------------------------- checks

@dataclass
class Source:
    record_id: str
    name: str
    role: str  # "official page" or "application page"
    url: str

    @property
    def key(self) -> str:
        return f"{self.record_id}::{'official' if self.role == 'official page' else 'application'}"


def collect_sources(records: list) -> list[Source]:
    sources, seen = [], set()
    for r in records:
        if not isinstance(r, dict) or not r.get("id"):
            continue
        for field_name, role in (("official_url", "official page"), ("application_url", "application page")):
            url = r.get(field_name)
            if isinstance(url, str) and url.startswith(("http://", "https://")) and (r["id"], url) not in seen:
                seen.add((r["id"], url))
                sources.append(Source(r["id"], str(r.get("name", r["id"])), role, url))
    return sources


def check_source(src: Source, prev: dict | None, fetch_fn: Callable[[str], FetchResult], today: str) -> dict:
    """Check one source and return its new state entry."""
    prev = prev if prev and prev.get("url") == src.url else {}  # URL changed in dataset: start fresh
    fr = fetch_fn(src.url)
    entry = {
        "record_id": src.record_id, "name": src.name, "role": src.role, "url": src.url,
        "last_checked": today,
        "baseline_hash": prev.get("baseline_hash"), "baseline_date": prev.get("baseline_date"),
        "latest_hash": prev.get("latest_hash"), "first_change_detected": prev.get("first_change_detected"),
        "consecutive_failures": 0, "error": "", "warning": "",
        "final_url": prev.get("final_url", ""), "etag": prev.get("etag", ""), "last_modified": prev.get("last_modified", ""),
        "text_length": prev.get("text_length", 0),
    }
    if not fr.ok:
        entry.update(last_result="failed", error=fr.error, consecutive_failures=prev.get("consecutive_failures", 0) + 1)
    else:
        fp = fingerprint(fr)
        entry.update(latest_hash=fp["hash"], warning=fp["warning"], text_length=fp["text_length"],
                     final_url=fr.final_url, etag=fr.etag, last_modified=fr.last_modified)
        if not entry["baseline_hash"]:
            entry.update(baseline_hash=fp["hash"], baseline_date=today, last_result="baseline_created", first_change_detected=None)
        elif fp["hash"] == entry["baseline_hash"]:
            entry.update(last_result="unchanged", first_change_detected=None)
        else:
            entry.update(last_result="changed", first_change_detected=prev.get("first_change_detected") or today)
    entry["change_pending"] = bool(entry["baseline_hash"] and entry["latest_hash"] and entry["baseline_hash"] != entry["latest_hash"])
    entry["needs_attention"] = entry["change_pending"] or entry["last_result"] == "failed"
    return entry


def run_checks(records: list, state: dict, fetch_fn: Callable[[str], FetchResult], today: str) -> dict:
    prev_sources = state.get("sources", {}) if isinstance(state, dict) else {}
    new_sources = {}
    for src in collect_sources(records):
        new_sources[src.key] = check_source(src, prev_sources.get(src.key), fetch_fn, today)
    return {"version": 1, "last_run": today, "sources": new_sources}


def acknowledge(state: dict, target: str, today: str) -> int:
    """Mark current page versions as human-reviewed. Returns how many sources changed."""
    count = 0
    for entry in state.get("sources", {}).values():
        if target in ("all", entry.get("record_id")) and entry.get("change_pending"):
            entry.update(baseline_hash=entry["latest_hash"], baseline_date=today, first_change_detected=None,
                         last_result="reviewed", change_pending=False)
            entry["needs_attention"] = False
            count += 1
    return count


# ------------------------------------------------------------------- reports

def _cell(text) -> str:
    return str(text).replace("|", "\\|").replace("\n", " ")


def _rows(entries: list[dict]) -> list[str]:
    lines = ["| Scholarship | Source | Checked | Result | Change detected | Manual review required |", "|---|---|---|---|---|---|"]
    for e in entries:
        result = RESULT_LABEL.get(e["last_result"], e["last_result"])
        if e["last_result"] == "failed":
            result += f" ({e['error']})"
        if e.get("warning"):
            result += f". Note: {e['warning']}"
        change = "Yes" if e["change_pending"] else ("Unknown" if e["last_result"] == "failed" else "No")
        review = "Yes" if e["needs_attention"] else "No"
        lines.append(f"| {_cell(e['name'])} | [{e['role']}]({e['url']}) | {e['last_checked']} | {_cell(result)} | {change} | {review} |")
    return lines


def summarise(state: dict) -> dict:
    entries = list(state["sources"].values())
    return {
        "total": len(entries),
        "changed": sum(e["change_pending"] for e in entries),
        "failed": sum(e["last_result"] == "failed" for e in entries),
        "baseline": sum(e["last_result"] == "baseline_created" for e in entries),
        "attention": [e for e in entries if e["needs_attention"]],
    }


def attention_fingerprint(attention: list[dict]) -> str:
    keys = sorted(f"{e['record_id']}|{e['role']}|{e['last_result']}|{e['latest_hash'] if e['change_pending'] else ''}" for e in attention)
    return hashlib.sha1("\n".join(keys).encode()).hexdigest()[:12]


LIMITS = [
    "A change means the page's visible text is different from the last version a person reviewed. It does not mean a deadline or rule changed; page menus, dates in footers or news items can also trigger it.",
    "An unchanged page does not prove the record is correct, and a reachable page does not mean a scholarship is open.",
    "Pages that build their content with JavaScript, sit behind a login, or block automated requests may not be checked reliably; these are reported as failed or low-text.",
    "Nothing here edits scholarships.json. A person must read the page and update the record.",
]


def render_report(state: dict) -> str:
    s = summarise(state)
    lines = ["# Scholarship source monitoring report", "",
             f"Run date: {state['last_run']}. Sources checked: {s['total']}. Changed: {s['changed']}. Could not be checked: {s['failed']}. First-time baselines: {s['baseline']}.", ""]
    if s["attention"]:
        lines += [f"## Needs human review ({len(s['attention'])})", ""] + _rows(s["attention"]) + [
            "", "What to do: open each page, compare it with the matching record in `scholarships.json`, update the record only if the official page confirms a change, "
            "then run `python monitor.py --acknowledge <scholarship id>` and commit the updated `monitoring/source_state.json`.", ""]
    else:
        lines += ["## Needs human review", "", "No source needs review in this run.", ""]
    lines += ["## All sources", ""] + _rows(sorted(state["sources"].values(), key=lambda e: (e["name"], e["role"]))) + ["", "## What this report can and cannot tell you", ""]
    lines += [f"- {x}" for x in LIMITS]
    return "\n".join(lines) + "\n"


def render_issue(state: dict) -> str:
    s = summarise(state)
    body = ["Automated weekly check of official scholarship pages. **No scholarship data was changed.**", "",
            f"{len(s['attention'])} source(s) need a person to look at them (run date {state['last_run']}).", ""]
    body += _rows(s["attention"]) + ["", "### How to resolve", "",
            "1. Open each flagged page and compare it with the record in `scholarships.json`.",
            "2. Update the record only if the official page confirms a change (deadline, availability, eligibility, links). Update `last_verified` and `source_checked`.",
            "3. Run `python monitor.py --acknowledge <scholarship id>` and commit `scholarships.json` and `monitoring/source_state.json`.",
            "4. Failed checks: confirm the page still exists. If it moved, update the URL in the record.", "",
            "### Limits", ""] + [f"- {x}" for x in LIMITS]
    body.append(f"\n<!-- attention-fingerprint: {attention_fingerprint(s['attention'])} -->")
    return "\n".join(body) + "\n"


# ----------------------------------------------------------------------- I/O

def load_json(path: Path, default):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


def write_text(path: Path, text: str):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(text, encoding="utf-8")
    os.replace(tmp, path)


def main(argv=None, fetch_fn: Callable[[str], FetchResult] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--data", type=Path, default=DATA_PATH)
    ap.add_argument("--state", type=Path, default=STATE_PATH)
    ap.add_argument("--report", type=Path, default=REPORT_PATH)
    ap.add_argument("--issue", type=Path, default=ISSUE_PATH)
    ap.add_argument("--github-output", type=Path, default=None, help="file to append key=value outputs to (GitHub Actions)")
    ap.add_argument("--summary", type=Path, default=None, help="file to append the report to (GitHub job summary)")
    ap.add_argument("--acknowledge", metavar="ID|all", help="mark current page versions as reviewed, then exit")
    ap.add_argument("--timeout", type=int, default=30)
    args = ap.parse_args(argv)
    today = datetime.now(timezone.utc).date().isoformat()

    state = load_json(args.state, {})
    if not isinstance(state, dict):
        state = {}

    if args.acknowledge:
        n = acknowledge(state, args.acknowledge, today)
        if n:
            write_text(args.state, json.dumps(state, indent=2, sort_keys=True) + "\n")
        print(f"Acknowledged {n} source(s).")
        return 0

    records = load_json(args.data, None)
    if not isinstance(records, list):
        print(f"Could not read a list of scholarships from {args.data}", file=sys.stderr)
        return 2

    fetch_fn = fetch_fn or (lambda url: fetch(url, timeout=args.timeout))
    new_state = run_checks(records, state, fetch_fn, today)
    write_text(args.state, json.dumps(new_state, indent=2, sort_keys=True) + "\n")
    report = render_report(new_state)
    write_text(args.report, report)
    s = summarise(new_state)
    if s["attention"]:
        write_text(args.issue, render_issue(new_state))
    elif args.issue.exists():
        args.issue.unlink()
    if args.summary:
        with args.summary.open("a", encoding="utf-8") as f:
            f.write(report)
    if args.github_output:
        with args.github_output.open("a", encoding="utf-8") as f:
            f.write(f"needs_attention={len(s['attention'])}\nchanged={s['changed']}\nfailed={s['failed']}\n"
                    f"fingerprint={attention_fingerprint(s['attention'])}\n")
    print(report)
    return 0


if __name__ == "__main__":
    sys.exit(main())
