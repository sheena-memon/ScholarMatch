"""Presentation layer: custom CSS and small HTML builders.

All text that comes from the dataset or the student is escaped before it is
placed in HTML. Every builder returns a single line of HTML (no blank lines,
no indentation) so Streamlit's Markdown parser leaves it alone.
"""
from __future__ import annotations

from html import escape

from matching import (CLOSING_SOON_DAYS, POTENTIAL, STALE_AFTER_DAYS, UNLIKELY,
                      VERIFY, MatchResult)
from data_loader import parse_date

STATUS_CLASS = {POTENTIAL: "potential", VERIFY: "verify", UNLIKELY: "unlikely"}
AVAIL_CLASS = {"Open": "open", "Unconfirmed": "unconfirmed", "Closed": "closed", "Deadline passed": "passed"}
VERIFICATION_LABEL = {
    "verified": "Checked against the official source",
    "partially_verified": "Partly checked; some details still need confirming",
    "outdated_cycle": "Based on a previous cycle only",
    "unconfirmed": "Not yet confirmed",
}

CSS = """
<style>
@import url('https://fonts.googleapis.com/css2?family=Bricolage+Grotesque:opsz,wght@12..96,500;12..96,700&family=Public+Sans:wght@400;500;600;700&display=swap');
:root{
  --ink:#16202B; --muted:#566170; --paper:#F4F7F5; --surface:#FFFFFF; --line:#DCE3DF;
  --pine:#0B5D4B; --pine-dark:#084437; --pine-tint:#E3F1EC;
  --ok-fg:#0A6B45; --ok-bg:#E2F3EA; --ok-line:#A9D8BF;
  --warn-fg:#8A5300; --warn-bg:#FDF0D3; --warn-line:#EBCB87;
  --mute-fg:#4F5B69; --mute-bg:#ECEFF2; --mute-line:#CBD2DA;
  --display:'Bricolage Grotesque','Segoe UI',system-ui,sans-serif;
  --body:'Public Sans','Segoe UI',system-ui,-apple-system,sans-serif;
}
html, body, .stApp, [data-testid="stAppViewContainer"]{background:var(--paper);color:var(--ink);font-family:var(--body);}
.stApp p, .stApp li, .stApp label, .stApp span, .stApp div{font-family:var(--body);}
#MainMenu, footer{visibility:hidden;}
header[data-testid="stHeader"]{background:transparent;}
.block-container{max-width:1080px;padding-top:1.25rem;padding-bottom:4rem;}
h1,h2,h3,.sm-display{font-family:var(--display)!important;color:var(--ink);letter-spacing:-0.01em;}
a{color:var(--pine);}
:focus-visible{outline:3px solid #2E8B74!important;outline-offset:2px;}

/* widgets */
[data-testid="stWidgetLabel"] p{font-weight:600;font-size:.9rem;color:var(--ink);}
[data-testid="stForm"]{border:none;padding:0;background:transparent;}
[data-testid="stVerticalBlockBorderWrapper"]{background:var(--surface);border-color:var(--line)!important;border-radius:10px;}
.stButton>button,.stFormSubmitButton>button{border-radius:8px;font-weight:600;font-family:var(--body);min-height:2.75rem;padding:.5rem 1.4rem;}
.stFormSubmitButton>button{width:100%;}
button[kind="primary"],button[data-testid="stBaseButton-primary"],button[data-testid="stBaseButton-primaryFormSubmit"]{background:var(--pine);border-color:var(--pine);color:#fff;}
button[kind="primary"]:hover,button[data-testid="stBaseButton-primary"]:hover,button[data-testid="stBaseButton-primaryFormSubmit"]:hover{background:var(--pine-dark);border-color:var(--pine-dark);color:#fff;}
[data-baseweb="select"]>div,[data-baseweb="input"],[data-baseweb="base-input"]{border-radius:8px;}

/* brand */
.sm-brand{display:flex;align-items:center;gap:.6rem;padding:.4rem 0 1.4rem;}
.sm-mark{width:34px;height:34px;border-radius:9px;background:var(--pine);color:#fff;display:grid;place-items:center;font-family:var(--display);font-weight:700;font-size:.95rem;}
.sm-brand-name{font-family:var(--display);font-weight:700;font-size:1.2rem;}
.sm-brand-name span{color:var(--pine);}

/* hero */
.sm-hero-title{font-size:clamp(2.1rem,4.6vw,3.3rem);line-height:1.08;font-weight:700;margin:.2rem 0 1rem;max-width:15em;}
.sm-hero-lead{font-size:1.1rem;line-height:1.6;color:var(--muted);max-width:34em;margin:0 0 1.4rem;}
.sm-panel{background:var(--surface);border:1px solid var(--line);border-radius:10px;padding:1.4rem 1.5rem;}
.sm-panel h3{font-size:1.05rem;margin:0 0 .8rem;}
.sm-panel ul{margin:0;padding-left:1.1rem;line-height:1.65;color:var(--ink);}
.sm-panel li{margin-bottom:.35rem;}
.sm-stats{display:flex;flex-wrap:wrap;gap:2.2rem;margin:2rem 0 .5rem;padding-top:1.3rem;border-top:1px solid var(--line);}
.sm-stat b{display:block;font-family:var(--display);font-size:1.7rem;line-height:1.1;}
.sm-stat span{color:var(--muted);font-size:.9rem;}

/* sections */
.sm-section{margin:2.6rem 0 .4rem;}
.sm-section h2{font-size:1.5rem;margin:0 0 .4rem;}
.sm-section p.sm-sub{color:var(--muted);margin:0 0 1rem;max-width:42em;}
.sm-steps{display:grid;grid-template-columns:repeat(auto-fit,minmax(210px,1fr));gap:14px;margin-top:1rem;}
.sm-step{background:var(--surface);border:1px solid var(--line);border-radius:10px;padding:1.1rem 1.2rem;}
.sm-step b{display:inline-grid;place-items:center;width:28px;height:28px;border-radius:50%;background:var(--pine-tint);color:var(--pine-dark);font-family:var(--display);margin-bottom:.6rem;}
.sm-step h3{font-size:1rem;margin:0 0 .3rem;}
.sm-step p{margin:0;color:var(--muted);font-size:.92rem;line-height:1.5;}
.sm-data-list{margin:.4rem 0 0;padding-left:1.1rem;line-height:1.7;}
.sm-form-head{margin:.2rem 0 .2rem;}
.sm-form-head h3{font-size:1.1rem;margin:0;}
.sm-form-head p{margin:.15rem 0 .6rem;color:var(--muted);font-size:.9rem;}

/* results */
.sm-tiles{display:grid;grid-template-columns:repeat(4,1fr);gap:12px;margin:.6rem 0 1rem;}
.sm-tile{background:var(--surface);border:1px solid var(--line);border-radius:10px;padding:.9rem 1rem;border-top-width:4px;}
.sm-tile b{display:block;font-family:var(--display);font-size:1.9rem;line-height:1.1;}
.sm-tile span{color:var(--muted);font-size:.88rem;}
.sm-tile.potential{border-top-color:var(--ok-fg);} .sm-tile.verify{border-top-color:#D99A1C;} .sm-tile.unlikely{border-top-color:#8A94A1;} .sm-tile.total{border-top-color:var(--pine);}
.sm-chips{display:flex;flex-wrap:wrap;gap:6px;margin:.2rem 0 .6rem;}
.sm-chip{background:var(--surface);border:1px solid var(--line);border-radius:999px;padding:.15rem .7rem;font-size:.85rem;color:var(--muted);}
.sm-empty{background:var(--surface);border:1px dashed var(--mute-line);border-radius:10px;padding:1.6rem;text-align:center;color:var(--muted);}

/* scholarship card */
.sm-card{background:var(--surface);border:1px solid var(--line);border-left-width:5px;border-radius:10px;padding:1.3rem 1.5rem;margin:0 0 1rem;}
.sm-card.potential{border-left-color:var(--ok-fg);} .sm-card.verify{border-left-color:#D99A1C;} .sm-card.unlikely{border-left-color:#8A94A1;}
.sm-card-top{display:flex;justify-content:space-between;gap:1rem;flex-wrap:wrap;align-items:flex-start;}
.sm-name{font-family:var(--display);font-size:1.3rem;line-height:1.25;font-weight:700;margin:0;}
.sm-provider{margin:.2rem 0 0;color:var(--muted);font-size:.92rem;}
.sm-badges{display:flex;gap:6px;flex-wrap:wrap;}
.sm-badge{border-radius:999px;padding:.2rem .75rem;font-size:.82rem;font-weight:600;border:1px solid;white-space:nowrap;display:inline-flex;align-items:center;gap:.4rem;}
.sm-badge.potential{color:var(--ok-fg);background:var(--ok-bg);border-color:var(--ok-line);}
.sm-badge.verify{color:var(--warn-fg);background:var(--warn-bg);border-color:var(--warn-line);}
.sm-badge.unlikely{color:var(--mute-fg);background:var(--mute-bg);border-color:var(--mute-line);}
.sm-badge.av{background:var(--surface);color:var(--ink);border-color:var(--line);}
.sm-dot{width:8px;height:8px;border-radius:50%;display:inline-block;}
.sm-dot.open{background:#1E9E67;} .sm-dot.unconfirmed{background:#D99A1C;} .sm-dot.closed{background:#8A94A1;} .sm-dot.passed{background:#8A94A1;}
.sm-facts{display:grid;grid-template-columns:repeat(auto-fit,minmax(190px,1fr));gap:.9rem 1.4rem;margin:1.1rem 0 .9rem;}
.sm-fact dt{font-size:.8rem;color:var(--muted);margin:0 0 .1rem;font-weight:500;}
.sm-fact dd{margin:0;font-size:.95rem;line-height:1.4;}
.sm-fact.wide{grid-column:1/-1;}
.sm-soon{margin-left:.4rem;background:var(--warn-bg);color:var(--warn-fg);border-radius:999px;padding:.05rem .5rem;font-size:.78rem;font-weight:600;}
.sm-overview{margin:0 0 .9rem;font-size:.95rem;line-height:1.55;color:var(--ink);}
.sm-fit{border-top:1px solid var(--line);padding-top:.9rem;display:grid;gap:.6rem;}
.sm-row{display:grid;grid-template-columns:150px 1fr;gap:.2rem .8rem;align-items:start;font-size:.92rem;}
.sm-row>b{font-weight:600;}
.sm-row ul{margin:0;padding-left:1.1rem;line-height:1.5;}
.sm-tag{display:inline-block;margin:0 5px 5px 0;padding:.1rem .6rem;border-radius:999px;background:var(--ok-bg);color:var(--ok-fg);border:1px solid var(--ok-line);font-size:.82rem;}
.sm-row.no>b{color:var(--mute-fg);} .sm-row.chk>b{color:var(--warn-fg);} .sm-row.yes>b{color:var(--ok-fg);}
.sm-count{margin:.2rem 0 0;color:var(--muted);font-size:.84rem;}
.sm-notice{margin:.8rem 0 0;padding:.55rem .8rem;border-radius:8px;background:var(--mute-bg);color:var(--mute-fg);font-size:.88rem;}
.sm-notice.warn{background:var(--warn-bg);color:var(--warn-fg);}
.sm-links{display:flex;gap:.6rem;flex-wrap:wrap;margin-top:1rem;}
.sm-link{display:inline-block;padding:.5rem 1rem;border-radius:8px;font-weight:600;font-size:.9rem;text-decoration:none;border:1px solid var(--pine);color:var(--pine);background:var(--surface);}
.sm-link.primary{background:var(--pine);color:#fff;}
.sm-link:hover{background:var(--pine-tint);} .sm-link.primary:hover{background:var(--pine-dark);}
details.sm-more{margin-top:1rem;border-top:1px solid var(--line);padding-top:.7rem;}
details.sm-more>summary{cursor:pointer;font-weight:600;color:var(--pine);padding:.2rem 0;}
.sm-more-body{display:grid;grid-template-columns:repeat(auto-fit,minmax(280px,1fr));gap:1rem 2rem;margin-top:.8rem;}
.sm-more-body h4{font-family:var(--display);font-size:.98rem;margin:0 0 .3rem;}
.sm-more-body ul{margin:0;padding-left:1.1rem;line-height:1.55;font-size:.9rem;}
.sm-more-body p{margin:0 0 .3rem;font-size:.9rem;line-height:1.5;}
.sm-more-body .full{grid-column:1/-1;}
.sm-src{color:var(--muted);}

.sm-ai-badge{display:inline-block;background:var(--pine-tint);color:var(--pine-dark);border:1px solid var(--ok-line);border-radius:999px;padding:.1rem .7rem;font-size:.8rem;font-weight:600;}
.sm-ai-note{color:var(--muted);font-size:.85rem;margin:.4rem 0 .9rem;line-height:1.45;}

@media (max-width:720px){
  .sm-tiles{grid-template-columns:repeat(2,1fr);}
  .sm-row{grid-template-columns:1fr;}
  .sm-card{padding:1.1rem;}
  .sm-stats{gap:1.4rem;}
}
@media (prefers-reduced-motion:reduce){*{transition:none!important;animation:none!important;}}
</style>
"""


def e(value) -> str:
    return escape(str(value if value is not None else ""), quote=True)


def safe_url(url: str) -> str:
    return escape(url, quote=True) if isinstance(url, str) and url.startswith(("http://", "https://")) else ""


def fmt_date(value) -> str:
    d = parse_date(value)
    return d.strftime("%d %b %Y") if d else ""


def brand_html() -> str:
    return '<div class="sm-brand"><span class="sm-mark">SM</span><span class="sm-brand-name">ScholarMatch <span>PK</span></span></div>'


def form_head(title: str, hint: str) -> str:
    return f'<div class="sm-form-head"><h3>{e(title)}</h3><p>{e(hint)}</p></div>'


def tiles_html(results: list[MatchResult]) -> str:
    counts = {s: sum(r.status == s for r in results) for s in (POTENTIAL, VERIFY, UNLIKELY)}
    items = [("total", len(results), "Scholarships checked"), ("potential", counts[POTENTIAL], "Potential matches"),
             ("verify", counts[VERIFY], "Need verification"), ("unlikely", counts[UNLIKELY], "Unlikely matches")]
    return '<div class="sm-tiles">' + "".join(
        f'<div class="sm-tile {k}"><b>{n}</b><span>{lbl}</span></div>' for k, n, lbl in items) + "</div>"


def chips_html(values: list[str]) -> str:
    return '<div class="sm-chips">' + "".join(f'<span class="sm-chip">{e(v)}</span>' for v in values) + "</div>"


def _deadline_html(r: MatchResult) -> str:
    s = r.scholarship
    text = fmt_date(s["deadline"])
    if r.availability == "Open" and text:
        extra = ""
        if r.days_to_deadline is not None and 0 <= r.days_to_deadline <= CLOSING_SOON_DAYS:
            when = "today" if r.days_to_deadline == 0 else f"in {r.days_to_deadline} days"
            extra = f'<span class="sm-soon">Closes {when}</span>'
        return f"{e(text)}{extra}"
    if r.availability == "Closed" and text:
        return f"{e(text)} (closed)"
    if r.availability == "Deadline passed" and text:
        return f"{e(text)} (passed)"
    return "Not confirmed"


def _li(items) -> str:
    return "<ul>" + "".join(f"<li>{e(i)}</li>" for i in items) + "</ul>"


def card_html(r: MatchResult, source_changed: bool = False) -> str:
    s = r.scholarship
    cls = STATUS_CLASS[r.status]
    av_cls = AVAIL_CLASS.get(r.availability, "unconfirmed")
    out = [f'<div class="sm-card {cls}">']
    out.append('<div class="sm-card-top"><div>'
               f'<h3 class="sm-name">{e(s["name"])}</h3><p class="sm-provider">{e(s["provider"])}</p></div>'
               f'<div class="sm-badges"><span class="sm-badge {cls}">{e(r.status)}</span>'
               f'<span class="sm-badge av"><span class="sm-dot {av_cls}"></span>{e(r.availability)}</span></div></div>')
    docs = len(s["documents"])
    out.append('<dl class="sm-facts">'
               f'<div class="sm-fact"><dt>Study destination</dt><dd>{e(", ".join(s["study_destination"]))}</dd></div>'
               f'<div class="sm-fact"><dt>Education levels</dt><dd>{e(", ".join(s["level"]))}</dd></div>'
               f'<div class="sm-fact"><dt>Application deadline</dt><dd>{_deadline_html(r)}</dd></div>'
               f'<div class="sm-fact"><dt>Required documents</dt><dd>{docs} listed in full details</dd></div>'
               f'<div class="sm-fact wide"><dt>Funding</dt><dd>{e(s["funding"])}</dd></div></dl>')
    if s["academic_rule"]:
        out.append(f'<p class="sm-overview">{e(s["academic_rule"])}</p>')

    rows = []
    if r.met:
        tags = "".join(f'<span class="sm-tag">{e(c.criterion)}</span>' for c in r.met)
        rows.append(f'<div class="sm-row yes"><b>Matches your profile</b><div>{tags}</div></div>')
    if r.unmet:
        rows.append(f'<div class="sm-row no"><b>Does not match</b>{_li(c.text for c in r.unmet)}</div>')
    shown = r.to_verify[:3]
    if shown:
        more = len(r.to_verify) - len(shown)
        tail = f'<p class="sm-count">+{more} more to check in full details.</p>' if more > 0 else ""
        rows.append(f'<div class="sm-row chk"><b>Still to verify</b><div>{_li(c.text for c in shown)}{tail}</div></div>')
    n_met, n_unmet, n_ver = len(r.met), len(r.unmet), len(r.to_verify)
    out.append('<div class="sm-fit">' + "".join(rows) +
               f'<p class="sm-count">{n_met} requirement{"s" if n_met != 1 else ""} met, '
               f'{n_unmet} not met, {n_ver} to verify.</p></div>')

    if r.availability == "Closed":
        note = s["deadline_note"] or "Applications are currently closed."
        out.append(f'<div class="sm-notice">Applications are closed. {e(note)}</div>')
    if source_changed:
        out.append('<div class="sm-notice warn">The official page has changed since this record was last reviewed, so some details may be out of date.</div>')
    if r.days_since_verified is not None and r.days_since_verified > STALE_AFTER_DAYS:
        out.append(f'<div class="sm-notice warn">This record was last verified {r.days_since_verified} days ago. Check the official page for updates.</div>')

    links = []
    if safe_url(s["official_url"]):
        links.append(f'<a class="sm-link primary" href="{safe_url(s["official_url"])}" target="_blank" rel="noopener noreferrer">Official scholarship page</a>')
    if safe_url(s["application_url"]):
        links.append(f'<a class="sm-link" href="{safe_url(s["application_url"])}" target="_blank" rel="noopener noreferrer">Application portal</a>')
    if links:
        out.append('<div class="sm-links">' + "".join(links) + "</div>")

    body = []
    if r.met:
        body.append(f'<div><h4>Requirements you meet</h4>{_li(c.text for c in r.met)}</div>')
    if len(r.to_verify) > 3:
        body.append(f'<div><h4>Everything to verify</h4>{_li(c.text for c in r.to_verify)}</div>')
    if r.reminders:
        body.append(f'<div><h4>Before you apply</h4>{_li(r.reminders)}</div>')
    elig = [x for x in (s["institution_rule"], s["deadline_note"]) if x]
    if elig:
        body.append('<div><h4>Eligibility and cycle notes</h4>' + "".join(f"<p>{e(x)}</p>" for x in elig) + "</div>")
    if s["documents"]:
        body.append(f'<div><h4>Documents checklist</h4>{_li(s["documents"])}</div>')
    if s["caveats"]:
        body.append(f'<div><h4>Important notes</h4>{_li(s["caveats"])}</div>')
    src = [f'Verification: {e(VERIFICATION_LABEL.get(s["verification_status"], "Not yet confirmed"))}']
    for label, key in (("Source checked", "source_checked"), ("Last verified", "last_verified"), ("Record updated", "last_updated")):
        if fmt_date(s[key]):
            src.append(f"{label}: {e(fmt_date(s[key]))}")
    src_html = "<p>" + "<br>".join(src) + "</p>"
    if s["source_notes"]:
        src_html += f'<p class="sm-src">{e(s["source_notes"])}</p>'
    body.append(f'<div class="full"><h4>Source</h4>{src_html}</div>')
    out.append('<details class="sm-more"><summary>View full details</summary>'
               f'<div class="sm-more-body">{"".join(body)}</div></details>')
    out.append("</div>")
    return "".join(out)
