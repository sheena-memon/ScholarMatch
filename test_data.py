import json
import shutil
from pathlib import Path

from conftest import ROOT
from data_loader import load_scholarships, validate_record

EXPECTED_IDS = {
    "hec_need_based_undergraduate", "china_government_scholarship_2027_28", "usefp_fulbright_2027",
    "daad_stem_masters_2027", "peef_masters_2025_26", "sindh_school_education_scholarship_2026_27",
}


def test_json_is_valid_and_loads_without_problems():
    json.loads((ROOT / "scholarships.json").read_text(encoding="utf-8"))
    records, problems = load_scholarships()
    assert problems == []
    assert len(records) == 6


def test_all_six_records_present():
    records, _ = load_scholarships()
    assert {r["id"] for r in records} == EXPECTED_IDS


def test_original_values_are_preserved_exactly():
    """Every key/value in the original dataset must be unchanged (new keys may be added)."""
    original = json.loads((ROOT / "tests/fixtures/scholarships_original.json").read_text(encoding="utf-8"))
    current = {r["id"]: r for r in json.loads((ROOT / "scholarships.json").read_text(encoding="utf-8"))}
    for old in original:
        new = current[old["id"]]
        for key, value in old.items():
            assert new[key] == value, f"{old['id']}.{key} was changed"


def test_official_links_and_deadlines_preserved():
    records = {r["id"]: r for r in load_scholarships()[0]}
    assert records["china_government_scholarship_2027_28"]["deadline"] == "2027-01-05"
    assert records["china_government_scholarship_2027_28"]["application_url"] == "https://scholarship.hec.gov.pk/"
    assert records["usefp_fulbright_2027"]["availability"] == "Closed"
    assert records["daad_stem_masters_2027"]["deadline"] is None  # not invented
    assert records["peef_masters_2025_26"]["availability"] == "Unconfirmed"
    for r in records.values():
        assert r["official_url"].startswith("https://")


def test_every_record_has_new_schema_fields():
    for r in load_scholarships()[0]:
        for key in ("last_verified", "last_updated", "verification_status", "field_rule", "institution_categories", "manual_checks"):
            assert r[key], f"{r['id']} missing {key}"


def test_missing_file_and_invalid_json_do_not_crash(tmp_path):
    assert load_scholarships(tmp_path / "nope.json")[0] == []
    bad = tmp_path / "bad.json"
    bad.write_text("{ not json", encoding="utf-8")
    records, problems = load_scholarships(bad)
    assert records == [] and "not valid JSON" in problems[0]
    notlist = tmp_path / "obj.json"
    notlist.write_text("{}", encoding="utf-8")
    assert load_scholarships(notlist)[0] == []


def test_malformed_records_are_skipped_not_fatal(tmp_path):
    good = json.loads((ROOT / "scholarships.json").read_text(encoding="utf-8"))[0]
    broken = {"id": "x", "name": "Broken"}
    dup = dict(good)
    path = tmp_path / "d.json"
    path.write_text(json.dumps([good, broken, "oops", dup]), encoding="utf-8")
    records, problems = load_scholarships(path)
    assert [r["id"] for r in records] == [good["id"]]
    assert len(problems) >= 3


def test_minimal_record_gets_defaults():
    rec, _ = validate_record({
        "id": "m", "name": "Mini", "provider": "P", "country": "C", "availability": "Closed",
        "official_url": "https://example.org", "level": ["PhD"], "study_destination": ["Germany"], "nationality": ["Any"]})
    assert rec["documents"] == [] and rec["deadline"] is None and rec["field_rule"] == {"mode": "any"}


def test_bad_deadline_is_not_presented_as_confirmed():
    rec, problems = validate_record({
        "id": "m", "name": "Mini", "provider": "P", "country": "C", "availability": "Open", "deadline": "soon",
        "official_url": "https://example.org", "level": ["PhD"], "study_destination": ["Germany"], "nationality": ["Any"]})
    assert rec["deadline"] is None and problems
