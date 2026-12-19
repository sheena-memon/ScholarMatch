from datetime import date
from html.parser import HTMLParser

from data_loader import load_scholarships
from matching import Profile, assess
from ui import card_html, tiles_html

TODAY = date(2026, 12, 20)
RECORDS = {r["id"]: r for r in load_scholarships()[0]}
VOID = {"br", "hr", "img", "input", "meta", "link"}


class Balance(HTMLParser):
    def __init__(self):
        super().__init__()
        self.stack, self.errors = [], []

    def handle_starttag(self, tag, attrs):
        if tag not in VOID:
            self.stack.append(tag)

    def handle_endtag(self, tag):
        if not self.stack or self.stack[-1] != tag:
            self.errors.append(tag)
        else:
            self.stack.pop()


def card(sid, today=TODAY, **profile):
    return card_html(assess(RECORDS[sid], Profile(**profile), today))


def test_every_card_is_balanced_html_without_blank_lines():
    for sid in RECORDS:
        html = card(sid, level="Master's", destination="Germany")
        p = Balance()
        p.feed(html)
        assert not p.errors and not p.stack, sid
        assert "\n\n" not in html and not html.startswith(" ")


def test_deadline_and_availability_display():
    china = card("china_government_scholarship_2027_28", level="Master's", destination="China")
    assert "05 Jan 2027" in china and "Closes in 16 days" in china and "Open" in china
    daad = card("daad_stem_masters_2027", level="Master's", destination="Germany")
    assert "Not confirmed" in daad and "Unconfirmed" in daad and "Jan 20" not in daad
    ful = card("usefp_fulbright_2027", level="Master's", destination="United States")
    assert "(closed)" in ful and "Applications are closed" in ful


def test_links_preserved():
    html = card("china_government_scholarship_2027_28")
    assert 'href="https://www.hec.gov.pk/Site/CGSP/default.aspx"' in html
    assert 'href="https://scholarship.hec.gov.pk/"' in html
    assert 'rel="noopener noreferrer"' in html


def test_dataset_text_is_escaped_and_unsafe_links_dropped():
    rec = dict(RECORDS["usefp_fulbright_2027"], name="<script>alert(1)</script>", official_url="javascript:alert(1)",
               application_url="")
    html = card_html(assess(rec, Profile(), TODAY))
    assert "<script>" not in html and "&lt;script&gt;" in html and "javascript:" not in html


def test_status_classes_and_tiles():
    html = card("china_government_scholarship_2027_28", level="Master's", destination="China")
    assert 'class="sm-card potential"' in html and "Potential match" in html
    assert "sm-card unlikely" in card("china_government_scholarship_2027_28", level="Master's", destination="Germany")
    results = [assess(r, Profile(level="Master's", destination="China"), TODAY) for r in RECORDS.values()]
    t = tiles_html(results)
    assert "Scholarships checked" in t and f"<b>{len(RECORDS)}</b>" in t


def test_stale_record_and_changed_source_notices():
    r = assess(RECORDS["usefp_fulbright_2027"], Profile(), date(2027, 6, 1))
    assert "last verified" in card_html(r)
    assert "changed since this record was last reviewed" in card_html(r, source_changed=True)
    assert "changed since" not in card_html(r)
