import os

from streamlit.testing.v1 import AppTest

from conftest import ROOT

APP = str(ROOT / "app.py")


def fresh():
    for key in ("ANTHROPIC_API_KEY", "GROQ_API_KEY", "OPENAI_API_KEY"):
        os.environ.pop(key, None)
    return AppTest.from_file(APP, default_timeout=60).run()


def test_app_starts_without_any_api_key_or_secrets():
    at = fresh()
    assert not at.exception
    assert any("Find the scholarships you can actually apply for" in m.value for m in at.markdown)


def test_full_flow_home_form_results():
    at = fresh()
    at.button(key="cta_start").click().run()
    assert not at.exception
    labels = {w.label for w in at.selectbox}
    assert {"Nationality", "What are you applying for?", "Where do you want to study?", "Field of study"} <= labels
    assert {"CGPA (4.0 scale)", "Percentage"} <= {n.label for n in at.number_input}  # both kept
    next(s for s in at.selectbox if s.label == "What are you applying for?").select("Master's")
    next(s for s in at.selectbox if s.label == "Where do you want to study?").select("China")
    at.button[-1].click().run()  # form submit
    assert not at.exception
    html = " ".join(m.value for m in at.markdown)
    assert "Your scholarship matches" in html and "Scholarships checked" in html
    assert "Chinese Government Scholarship Programme 2027–28" in html and "Potential match" in html
    assert html.count('class="sm-card ') == 6  # all six records evaluated and shown


def test_filters_work_and_empty_state():
    at = fresh()
    at.button(key="cta_start").click().run()
    next(s for s in at.selectbox if s.label == "What are you applying for?").select("Master's")
    at.button[-1].click().run()
    next(m for m in at.multiselect if m.label == "Study destination").select("Germany").run()
    html = " ".join(m.value for m in at.markdown)
    assert html.count('class="sm-card ') == 1 and "DAAD" in html
    next(m for m in at.multiselect if m.label == "Match status").select("Potential match").run()
    assert "No scholarships match these filters" in " ".join(m.value for m in at.markdown)


def test_blank_optional_fields_do_not_block_submission():
    at = fresh()
    at.button(key="cta_start").click().run()
    assert all(n.value is None for n in at.number_input)
    at.button[-1].click().run()
    assert not at.exception and at.session_state["view"] == "results"
