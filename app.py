"""ScholarMatch PK - Streamlit app (UI only; rules live in matching.py)."""
from __future__ import annotations

import json
from dataclasses import asdict

import streamlit as st

import ai_guidance
from data_loader import load_monitor_flags, load_scholarships, parse_date
from matching import (ANY_DESTINATION, DOMICILE_UNKNOWN, Profile, UNLIKELY, POTENTIAL, VERIFY,
                      evaluate_all, sort_results, validate_profile)
from ui import CSS, brand_html, card_html, chips_html, e, fmt_date, form_head, tiles_html

st.set_page_config(page_title="ScholarMatch PK", page_icon="🎓", layout="wide")
st.markdown(CSS, unsafe_allow_html=True)

LEVELS = ["Undergraduate", "Master's", "PhD", "Secondary", "Higher Secondary"]
DESTINATIONS = ["Pakistan", "United States", "Germany", "China", ANY_DESTINATION]
DOMICILES = ["Sindh", "Punjab", "Khyber Pakhtunkhwa", "Balochistan", "Islamabad", "AJK", "Gilgit-Baltistan", DOMICILE_UNKNOWN]
INSTITUTIONS = {
    "Public": "Public",
    "Private": "Private",
    "Partner university or institution": "Partner",
    "Not decided / not sure": "Any",
}
FIELDS = ["Computer Science", "Engineering", "Mathematics", "Natural Sciences", "Medicine", "Business",
          "Social Sciences", "Arts and Humanities", "Other / undecided"]
STATUSES = ["Planning to apply", "Admitted", "Currently enrolled", "Completed previous degree"]
SORTS = ["Best fit", "Deadline (soonest first)", "Name (A to Z)"]


@st.cache_data
def get_data():
    return load_scholarships()


def go(view: str):
    st.session_state["view"] = view
    st.rerun()


def pick(options, value, fallback=0):
    return options.index(value) if value in options else fallback


# ------------------------------------------------------------------ sections

def render_about(records, last_run):
    st.markdown(
        '<div class="sm-section"><h2>How ScholarMatch PK works</h2>'
        '<div class="sm-steps">'
        '<div class="sm-step"><b>1</b><h3>Enter your profile</h3><p>Your education level, study plans, results, domicile and circumstances.</p></div>'
        '<div class="sm-step"><b>2</b><h3>We compare the rules</h3><p>Your profile is checked against each scholarship\'s recorded eligibility criteria.</p></div>'
        '<div class="sm-step"><b>3</b><h3>See relevant opportunities</h3><p>Results are grouped as potential matches, needs verification or unlikely matches.</p></div>'
        '<div class="sm-step"><b>4</b><h3>Apply with confidence</h3><p>Each result explains the match and lists requirements, deadlines, documents and official links.</p></div>'
        '</div></div>', unsafe_allow_html=True)
    monitoring = (f"Official source pages are checked automatically each week; the last check was on {e(fmt_date(last_run))}."
                  if parse_date(last_run) else
                  "Official source pages are checked automatically each week once the monitoring workflow has run in your repository.")
    st.markdown(
        '<div class="sm-section"><h2>About the data</h2>'
        '<ul class="sm-data-list">'
        '<li>Scholarship details are collected from official provider sources, and each record shows when it was checked.</li>'
        '<li>Everything sits in one structured database, and matching follows fixed eligibility rules. No AI model decides eligibility.</li>'
        f'<li>{monitoring} A changed page is flagged for a person to review; records are never rewritten automatically.</li>'
        '<li>Optional AI Scholarship Guidance explains your results in plain language. It is written by an AI model from the database and never decides eligibility.</li>'
        '<li>Always confirm deadlines and requirements on the official scholarship page before you apply.</li>'
        f'</ul></div>', unsafe_allow_html=True)


def render_home(records, last_run):
    st.markdown(brand_html(), unsafe_allow_html=True)
    destinations = sorted({d for r in records for d in r["study_destination"]})
    dest_text = ", ".join(destinations[:-1]) + f" and {destinations[-1]}" if len(destinations) > 1 else "".join(destinations)
    verified = [parse_date(r["last_verified"] or r["source_checked"]) for r in records]
    verified = [v for v in verified if v]
    left, right = st.columns([3, 2], gap="large")
    with left:
        st.markdown(
            '<h1 class="sm-hero-title">Find the scholarships you can actually apply for.</h1>'
            '<p class="sm-hero-lead">ScholarMatch PK is for students in Pakistan looking for funding for school, '
            f'undergraduate, Master\'s or PhD study in {e(dest_text)}. Enter your profile once and see what you meet, '
            'what you don\'t, and what to confirm, with deadlines, documents and official links.</p>',
            unsafe_allow_html=True)
        if st.button("Find my scholarships", type="primary", key="cta_start"):
            go("profile")
    with right:
        st.markdown(
            '<div class="sm-panel"><h3>For every scholarship you get</h3><ul>'
            '<li>A clear match status based on published eligibility rules</li>'
            '<li>The requirements you meet, miss, or still need to check</li>'
            '<li>Funding, deadline and availability</li>'
            '<li>A document checklist</li>'
            '<li>Links to the official page and application portal</li></ul></div>', unsafe_allow_html=True)
    stats = [(str(len(records)), "scholarships in the database"), (str(len(destinations)), "study destinations")]
    if verified:
        stats.append((max(verified).strftime("%d %b %Y"), "most recent source check"))
    st.markdown('<div class="sm-stats">' + "".join(
        f'<div class="sm-stat"><b>{e(n)}</b><span>{e(t)}</span></div>' for n, t in stats) + "</div>",
        unsafe_allow_html=True)
    render_about(records, last_run)


def render_profile_form():
    st.markdown(brand_html(), unsafe_allow_html=True)
    if st.button("Back", key="back_home"):
        go("home")
    st.markdown('<h1 class="sm-display" style="font-size:2rem;margin:.6rem 0 .2rem">Tell us about you</h1>'
                '<p style="color:var(--muted);margin:0 0 1rem">Only your education level and study destination are essential. '
                'Leave a result or income blank if you don\'t know it; we\'ll flag it as something to check rather than rule you out.</p>',
                unsafe_allow_html=True)
    d = st.session_state.get("form_defaults", {})
    inst_labels = list(INSTITUTIONS)
    with st.form("student_profile", border=False):
        with st.container(border=True):
            st.markdown(form_head("About you", "Where you are from."), unsafe_allow_html=True)
            c1, c2 = st.columns(2)
            nationality = c1.selectbox("Nationality", ["Pakistani", "Other"], index=pick(["Pakistani", "Other"], d.get("nationality")))
            domicile = c2.selectbox("Domicile (province or region)", DOMICILES, index=pick(DOMICILES, d.get("domicile"), len(DOMICILES) - 1),
                                    help="Pick 'Other / not sure' if you do not know. We will flag it instead of ruling you out.")
        with st.container(border=True):
            st.markdown(form_head("What you want to study", "Your plans for the next stage."), unsafe_allow_html=True)
            c1, c2 = st.columns(2)
            level = c1.selectbox("What are you applying for?", LEVELS, index=pick(LEVELS, d.get("level")))
            destination = c2.selectbox("Where do you want to study?", DESTINATIONS, index=pick(DESTINATIONS, d.get("destination")))
            field = c1.selectbox("Field of study", FIELDS, index=pick(FIELDS, d.get("field"), len(FIELDS) - 1))
            inst_label = c2.selectbox("Institution type (current or intended)", inst_labels,
                                      index=pick(inst_labels, d.get("inst_label"), len(inst_labels) - 1))
        with st.container(border=True):
            st.markdown(form_head("Your academic record", "Enter what applies to you. Both fields are optional."), unsafe_allow_html=True)
            c1, c2, c3 = st.columns(3)
            academic_status = c1.selectbox("Current status", STATUSES, index=pick(STATUSES, d.get("academic_status")))
            cgpa = c2.number_input("CGPA (4.0 scale)", min_value=0.0, max_value=4.0, value=d.get("cgpa"), step=0.01,
                                   format="%.2f", placeholder="e.g. 3.20")
            percentage = c3.number_input("Percentage", min_value=0.0, max_value=100.0, value=d.get("percentage"), step=0.5,
                                         format="%.1f", placeholder="e.g. 72.5")
        with st.container(border=True):
            st.markdown(form_head("Your circumstances", "Used for scholarships that consider financial need."), unsafe_allow_html=True)
            c1, c2 = st.columns(2)
            income = c1.number_input("Total family income per month (PKR)", min_value=0, max_value=10_000_000,
                                     value=d.get("income"), step=5000, placeholder="Leave blank if unknown")
            needs = ["Yes", "No", "Not sure"]
            financial_need = c2.selectbox("Do you need financial assistance?", needs, index=pick(needs, d.get("financial_need"), 2))
        with st.container(border=True):
            st.markdown(form_head("Test scores", "Tick the tests you already have."), unsafe_allow_html=True)
            has_english_test = st.checkbox("I have an IELTS, TOEFL or other accepted English-language test score",
                                           value=d.get("has_english_test", False))
            has_gre = st.checkbox("I have taken the GRE General Test", value=d.get("has_gre", False))
        submitted = st.form_submit_button("Show my matches", type="primary")

    if submitted:
        profile = Profile(
            nationality=nationality, level=level, destination=destination, domicile=domicile,
            institution_type=INSTITUTIONS[inst_label], field=field, academic_status=academic_status,
            cgpa=cgpa if cgpa else None, percentage=percentage if percentage else None,
            monthly_income=int(income) if income else None, financial_need=financial_need,
            has_english_test=has_english_test, has_gre=has_gre)
        problems = validate_profile(profile)
        if problems:
            for p in problems:
                st.error(p)
            return
        st.session_state["profile"] = profile
        st.session_state["form_defaults"] = {
            "nationality": nationality, "domicile": domicile, "level": level, "destination": destination,
            "field": field, "inst_label": inst_label, "academic_status": academic_status, "cgpa": cgpa,
            "percentage": percentage, "income": income, "financial_need": financial_need,
            "has_english_test": has_english_test, "has_gre": has_gre}
        go("results")


# ------------------------------------------------------------ AI guidance
# Optional feature. It only explains results the rule-based engine already
# produced, and it runs only when a student clicks a button.

AI_NOTE = ("This guidance was written by an AI model (Groq) from the scholarship record and your match result above. "
           "It can make mistakes and does not decide eligibility. Check the official scholarship page before you apply.")
AI_SEND_NOTE = "Clicking the button sends your profile details and this scholarship's record to Groq's AI service."


def _ai_state():
    st.session_state.setdefault("ai_cache", {})
    st.session_state.setdefault("ai_calls", 0)
    st.session_state.setdefault("qa_history", [])


def _profile_key(profile: Profile) -> str:
    return json.dumps(asdict(profile), sort_keys=True)


def _ai_budget_left() -> bool:
    return st.session_state["ai_calls"] < ai_guidance.MAX_CALLS_PER_SESSION


def _show_ai_text(text: str):
    st.markdown('<span class="sm-ai-badge">AI-generated guidance</span>', unsafe_allow_html=True)
    st.markdown(f'<p class="sm-ai-note">{e(AI_NOTE)}</p>', unsafe_allow_html=True)
    st.markdown(text)  # no unsafe_allow_html: model output cannot inject HTML


def render_ai_panel(profile: Profile, r, ready: bool):
    sid = r.scholarship["id"]
    key = (sid, _profile_key(profile))
    cache = st.session_state["ai_cache"]
    with st.expander("AI Scholarship Guidance"):
        if not ready:
            st.info(ai_guidance.UNAVAILABLE_MESSAGE)
            return
        if key not in cache:
            st.caption("Get a personalised explanation, what to check, an application checklist and a plain-language summary. " + AI_SEND_NOTE)
            if st.button("Generate AI guidance", key=f"ai_{sid}"):
                if not _ai_budget_left():
                    st.warning("You have reached the AI guidance limit for this session. Reload the page to start a new session.")
                else:
                    with st.spinner("Writing your guidance..."):
                        result = ai_guidance.guidance_for(profile, r)
                    st.session_state["ai_calls"] += 1
                    if result.ok:
                        cache[key] = result.text
                    else:
                        st.warning(result.message)
        if key in cache:
            _show_ai_text(cache[key])


def render_qa(profile: Profile, results, ready: bool):
    st.markdown('<div class="sm-section"><h2>Ask about these scholarships</h2>'
                '<p class="sm-sub">Ask a question and get an answer based on the scholarship records in the database.</p></div>',
                unsafe_allow_html=True)
    if not ready:
        st.info(ai_guidance.UNAVAILABLE_MESSAGE)
        return
    by_name = {r.scholarship["name"]: r for r in results}
    with st.form("qa_form"):
        scope = st.selectbox("Which scholarship?", ["All scholarships"] + list(by_name))
        question = st.text_area("Your question", max_chars=ai_guidance.MAX_QUESTION_CHARS, height=90,
                                placeholder="For example: Which of these need an English test?")
        st.caption("Your question, your profile details and the scholarship records are sent to Groq's AI service.")
        asked = st.form_submit_button("Ask")
    if asked:
        if not question.strip():
            st.warning("Type a question first.")
        elif not _ai_budget_left():
            st.warning("You have reached the AI guidance limit for this session. Reload the page to start a new session.")
        else:
            scope_results = list(by_name.values()) if scope == "All scholarships" else [by_name[scope]]
            with st.spinner("Looking through the scholarship records..."):
                result = ai_guidance.answer_question(profile, scope_results, question)
            st.session_state["ai_calls"] += 1
            if result.ok:
                st.session_state["qa_history"].append((scope, question.strip(), result.text))
            else:
                st.warning(result.message)
    for scope, q, a in reversed(st.session_state["qa_history"][-5:]):
        with st.container(border=True):
            st.markdown(f"**You asked** ({scope}): {q}".replace("<", "&lt;"))
            _show_ai_text(a)


def profile_chips(p: Profile) -> list[str]:
    chips = [p.nationality, p.level, p.destination, p.field]
    if p.domicile != DOMICILE_UNKNOWN:
        chips.append(f"{p.domicile} domicile")
    if p.cgpa is not None:
        chips.append(f"CGPA {p.cgpa:g}")
    if p.percentage is not None:
        chips.append(f"{p.percentage:g}%")
    if p.monthly_income is not None:
        chips.append(f"Rs. {p.monthly_income:,}/month")
    return chips


def render_results(records, last_run, flagged):
    profile: Profile = st.session_state["profile"]
    st.markdown(brand_html(), unsafe_allow_html=True)
    top, btn1, btn2 = st.columns([5, 1.2, 1.2])
    top.markdown('<h1 class="sm-display" style="font-size:2rem;margin:0 0 .3rem">Your scholarship matches</h1>', unsafe_allow_html=True)
    if btn1.button("Edit profile", key="edit_profile"):
        go("profile")
    if btn2.button("Start over", key="start_over"):
        st.session_state.pop("form_defaults", None)
        st.session_state.pop("profile", None)
        go("home")
    st.markdown(chips_html(profile_chips(profile)), unsafe_allow_html=True)

    results = evaluate_all(records, profile)
    st.markdown(tiles_html(results), unsafe_allow_html=True)

    f1, f2, f3, f4, f5 = st.columns(5)
    status_sel = f1.multiselect("Match status", [POTENTIAL, VERIFY, UNLIKELY], placeholder="All statuses")
    dest_sel = f2.multiselect("Study destination", sorted({d for r in records for d in r["study_destination"]}), placeholder="All destinations")
    level_sel = f3.multiselect("Education level", [l for l in LEVELS if any(l in r["level"] for r in records)], placeholder="All levels")
    avail_sel = f4.multiselect("Availability", sorted({r.availability for r in results}), placeholder="Any availability")
    sort_mode = f5.selectbox("Sort by", SORTS)

    shown = [r for r in results
             if (not status_sel or r.status in status_sel)
             and (not dest_sel or set(dest_sel) & set(r.scholarship["study_destination"]))
             and (not level_sel or set(level_sel) & set(r.scholarship["level"]))
             and (not avail_sel or r.availability in avail_sel)]
    shown = sort_results(shown, sort_mode)

    st.caption(f"Showing {len(shown)} of {len(results)} scholarships. Results are ordered by how well they fit your profile, not by prestige or chance of winning.")
    if not shown:
        st.markdown('<div class="sm-empty">No scholarships match these filters. Clear a filter to see more.</div>', unsafe_allow_html=True)
    _ai_state()
    ai_ready = ai_guidance.is_available()
    for r in shown:
        st.markdown(card_html(r, source_changed=r.scholarship["id"] in flagged), unsafe_allow_html=True)
        render_ai_panel(profile, r, ai_ready)
    render_qa(profile, results, ai_ready)
    st.caption("A match is a preliminary comparison with published rules. The scholarship provider makes the final decision.")
    with st.expander("How ScholarMatch PK works and about the data"):
        render_about(records, last_run)


# ---------------------------------------------------------------------- main

def main():
    records, problems = get_data()
    flagged, last_run = load_monitor_flags()
    if not records:
        st.markdown(brand_html(), unsafe_allow_html=True)
        st.error("The scholarship database could not be loaded, so matching is unavailable right now.")
        for p in problems:
            st.write("• " + p)
        return

    view = st.session_state.get("view", "home")
    if view == "results" and "profile" not in st.session_state:
        view = "profile"
    if view == "profile":
        render_profile_form()
    elif view == "results":
        render_results(records, last_run, flagged)
    else:
        render_home(records, last_run)
    if problems:
        with st.expander("Data notes for maintainers"):
            for p in problems:
                st.write("• " + p)


main()
