import json
import threading
from functools import partial
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import monitor
from conftest import ROOT
from data_loader import load_monitor_flags
from monitor import FetchResult

LONG = "Scholarship information. " * 30


def page(body=LONG, extra=""):
    return f"<html><head><title>T</title><script>var x=1;</script></head><body><nav>menu</nav><p>{body}</p>{extra}</body></html>"


def make_fetch(pages):
    """pages: url -> html string, or None for failure."""
    def fetch(url):
        content = pages.get(url)
        if content is None:
            return FetchResult(False, 503, error="HTTP 503 Service Unavailable")
        return FetchResult(True, 200, url, "text/html; charset=utf-8", content.encode())
    return fetch


RECORDS = [
    {"id": "a", "name": "Scholarship A", "official_url": "https://a.example/info", "application_url": "https://a.example/apply"},
    {"id": "b", "name": "Scholarship B", "official_url": "https://b.example/info", "application_url": ""},
]
ALL_OK = {"https://a.example/info": page(), "https://a.example/apply": page("apply " * 60), "https://b.example/info": page("b " * 200)}


def run(pages, state=None, today="2026-12-20", records=RECORDS):
    return monitor.run_checks(records, state or {}, make_fetch(pages), today)


def entry(state, rid, role="official"):
    return state["sources"][f"{rid}::{role}"]


def test_text_extraction_ignores_scripts_and_whitespace():
    a = monitor.extract_text(b"<p>Deadline:   5 January</p><script>track()</script>")
    b = monitor.extract_text(b"<p>deadline: 5\n january</p>")
    assert a == b == "deadline: 5 january"


def test_collects_each_official_and_application_url_once():
    srcs = monitor.collect_sources(RECORDS + [{"id": "c", "name": "C", "official_url": "ftp://bad", "application_url": "https://c.example"}, "junk"])
    assert [s.url for s in srcs] == ["https://a.example/info", "https://a.example/apply", "https://b.example/info", "https://c.example"]


def test_first_run_creates_baseline_without_alarm():
    s = run(ALL_OK)
    assert len(s["sources"]) == 3
    assert all(e["last_result"] == "baseline_created" and not e["needs_attention"] for e in s["sources"].values())


def test_unchanged_page_is_not_flagged():
    s2 = run(ALL_OK, run(ALL_OK), "2026-12-27")
    assert all(e["last_result"] == "unchanged" and e["last_checked"] == "2026-12-27" for e in s2["sources"].values())
    assert monitor.summarise(s2)["attention"] == []


def test_changed_page_is_flagged_for_review_and_stays_flagged():
    s1 = run(ALL_OK)
    changed = dict(ALL_OK, **{"https://a.example/info": page(extra="<p>New deadline 1 March</p>")})
    s2 = run(changed, s1, "2026-12-27")
    e = entry(s2, "a")
    assert e["last_result"] == "changed" and e["change_pending"] and e["needs_attention"]
    assert e["first_change_detected"] == "2026-12-27"
    s3 = run(changed, s2, "2027-01-03")  # still flagged until a human acknowledges it
    assert entry(s3, "a")["needs_attention"] and entry(s3, "a")["first_change_detected"] == "2026-12-27"
    assert len(monitor.summarise(s3)["attention"]) == 1


def test_failure_is_reported_not_treated_as_unchanged_and_baseline_kept():
    s1 = run(ALL_OK)
    s2 = run(dict(ALL_OK, **{"https://b.example/info": None}), s1, "2026-12-27")
    e = entry(s2, "b")
    assert e["last_result"] == "failed" and e["needs_attention"] and e["consecutive_failures"] == 1
    assert e["baseline_hash"] == entry(s1, "b")["baseline_hash"]
    s3 = run(dict(ALL_OK, **{"https://b.example/info": None}), s2, "2027-01-03")
    assert entry(s3, "b")["consecutive_failures"] == 2
    s4 = run(ALL_OK, s3, "2027-01-10")  # recovery
    assert entry(s4, "b")["last_result"] == "unchanged" and not entry(s4, "b")["needs_attention"]


def test_failure_does_not_hide_a_pending_change():
    s1 = run(ALL_OK)
    changed = dict(ALL_OK, **{"https://a.example/info": page("different " * 50)})
    s2 = run(changed, s1, "2026-12-27")
    s3 = run(dict(changed, **{"https://a.example/info": None}), s2, "2027-01-03")
    assert entry(s3, "a")["change_pending"]


def test_acknowledge_clears_flag_and_sets_new_baseline():
    s1 = run(ALL_OK)
    changed = dict(ALL_OK, **{"https://a.example/info": page("different " * 50)})
    s2 = run(changed, s1, "2026-12-27")
    assert monitor.acknowledge(s2, "b", "2026-12-28") == 0
    assert monitor.acknowledge(s2, "a", "2026-12-28") == 1
    assert not entry(s2, "a")["needs_attention"]
    assert run(changed, s2, "2027-01-03")["sources"]["a::official"]["last_result"] == "unchanged"


def test_url_change_in_dataset_resets_baseline():
    s1 = run(ALL_OK)
    moved = [dict(RECORDS[0], official_url="https://a.example/new")] + RECORDS[1:]
    s2 = run(dict(ALL_OK, **{"https://a.example/new": page("new site " * 50)}), s1, "2026-12-27", moved)
    assert entry(s2, "a")["last_result"] == "baseline_created"


def test_low_text_pages_get_a_warning():
    s = run(dict(ALL_OK, **{"https://b.example/info": "<html><body><div id='app'></div><script>load()</script></body></html>"}))
    assert "JavaScript" in entry(s, "b")["warning"]


def test_non_html_files_are_hashed_as_bytes():
    def fetch(url):
        return FetchResult(True, 200, url, "application/pdf", b"%PDF-1.4 content" + (b"x" if "v2" in url else b""))
    a = monitor.fingerprint(fetch("https://x/v1.pdf"))
    b = monitor.fingerprint(fetch("https://x/v2.pdf"))
    assert a["kind"] == "file" and a["hash"] != b["hash"]


def test_report_contains_required_columns_and_values():
    s2 = run(dict(ALL_OK, **{"https://b.example/info": None, "https://a.example/info": page("changed " * 60)}), run(ALL_OK), "2026-12-27")
    report = monitor.render_report(s2)
    for needle in ("Scholarship A", "Scholarship B", "https://a.example/info", "2026-12-27", "Changed since last review",
                   "Could not be checked", "Manual review required", "Change detected", "HTTP 503", "cannot tell you"):
        assert needle in report
    assert "Needs human review (2)" in report


def test_issue_fingerprint_is_stable_but_changes_with_new_findings():
    s1 = run(ALL_OK)
    c1 = run(dict(ALL_OK, **{"https://a.example/info": page("one " * 60)}), s1, "2026-12-27")
    c1_again = run(dict(ALL_OK, **{"https://a.example/info": page("one " * 60)}), c1, "2027-01-03")
    assert monitor.attention_fingerprint(monitor.summarise(c1)["attention"]) == monitor.attention_fingerprint(monitor.summarise(c1_again)["attention"])
    c2 = run(dict(ALL_OK, **{"https://a.example/info": page("two " * 60)}), c1, "2027-01-10")
    assert monitor.attention_fingerprint(monitor.summarise(c1)["attention"]) != monitor.attention_fingerprint(monitor.summarise(c2)["attention"])
    assert "attention-fingerprint:" in monitor.render_issue(c1)


def test_main_never_modifies_scholarship_data(tmp_path):
    data = tmp_path / "scholarships.json"
    data.write_text((ROOT / "scholarships.json").read_text(encoding="utf-8"), encoding="utf-8")
    before = data.read_bytes()
    urls = {u: page(u) for r in json.loads(before) for u in (r["official_url"], r["application_url"]) if u}
    paths = dict(state=tmp_path / "m" / "state.json", report=tmp_path / "m" / "report.md", issue=tmp_path / "m" / "issue.md")
    args = ["--data", str(data), "--state", str(paths["state"]), "--report", str(paths["report"]), "--issue", str(paths["issue"]),
            "--github-output", str(tmp_path / "out.txt"), "--summary", str(tmp_path / "sum.md")]
    assert monitor.main(args, fetch_fn=make_fetch(urls)) == 0
    assert not paths["issue"].exists() and "needs_attention=0" in (tmp_path / "out.txt").read_text()
    # a source changes: flagged, report + issue written, data file untouched
    first = next(iter(urls))
    urls[first] = page("The deadline was extended to 1 March. " * 20)
    assert monitor.main(args, fetch_fn=make_fetch(urls)) == 0
    assert paths["issue"].exists() and "needs_attention=1" in (tmp_path / "out.txt").read_text()
    assert data.read_bytes() == before
    assert (tmp_path / "sum.md").read_text().count("Scholarship source monitoring report") == 2


def test_main_survives_missing_data_file(tmp_path):
    assert monitor.main(["--data", str(tmp_path / "none.json"), "--state", str(tmp_path / "s.json"),
                         "--report", str(tmp_path / "r.md")], fetch_fn=make_fetch({})) == 2


def test_app_reads_monitor_state_and_tolerates_bad_files(tmp_path):
    s1 = run(ALL_OK)
    s2 = run(dict(ALL_OK, **{"https://a.example/info": page("changed " * 60)}), s1, "2026-12-27")
    good = tmp_path / "state.json"
    good.write_text(json.dumps(s2), encoding="utf-8")
    assert load_monitor_flags(good) == ({"a"}, "2026-12-27")
    assert load_monitor_flags(tmp_path / "missing.json") == (set(), None)
    bad = tmp_path / "bad.json"
    bad.write_text("nope", encoding="utf-8")
    assert load_monitor_flags(bad) == (set(), None)


# ---- real HTTP behaviour against a local server ----------------------------
class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path == "/ok":
            body, code, ctype = page().encode(), 200, "text/html; charset=utf-8"
        elif self.path == "/missing":
            body, code, ctype = b"nope", 404, "text/plain"
        else:
            body, code, ctype = b"%PDF-1.4 data", 200, "application/pdf"
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *a):
        pass


def test_real_fetch_against_local_server():
    server = HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{server.server_port}"
    try:
        ok = monitor.fetch(base + "/ok", timeout=5, retries=1)
        assert ok.ok and ok.status == 200 and monitor.fingerprint(ok)["kind"] == "html"
        missing = monitor.fetch(base + "/missing", timeout=5, retries=1)
        assert not missing.ok and missing.status == 404 and "404" in missing.error
        assert monitor.fingerprint(monitor.fetch(base + "/doc.pdf", timeout=5, retries=1))["kind"] == "file"
    finally:
        server.shutdown()
    dead = monitor.fetch("http://127.0.0.1:1/", timeout=2, retries=2, pause=0)
    assert not dead.ok and dead.error
