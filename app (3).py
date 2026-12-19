import json
from datetime import date, datetime
from pathlib import Path
import streamlit as st

st.set_page_config(page_title="ScholarMatch PK", page_icon="🎓", layout="wide")

DATA_PATH = Path(__file__).parent / "scholarships.json"

@st.cache_data
def load_scholarships():
    with DATA_PATH.open("r", encoding="utf-8") as f:
        return json.load(f)

def normalise(x):
    return (x or "").strip().lower()

def assess(s, p):
    reasons, gaps, blockers = [], [], []
    # Nationality and level are hard filters when known.
    if p["nationality"] not in s.get("nationality", ["Any"]):
        blockers.append("Nationality does not match the listed target group.")
    if p["level"] not in s.get("level", []):
        blockers.append("Your current/target education level does not match this scholarship.")
    if p["study_destination"] not in s.get("study_destination", []):
        blockers.append("Your selected study destination does not match.")
    if p["domicile"] not in ("Other / not applicable", "Any") and "Any" not in s.get("domicile", []) and p["domicile"] not in s.get("domicile", []):
        blockers.append("Your domicile does not match the listed domicile requirement.")
    if p["institution_type"] not in ("Any", "Partner university") and "Any" not in s.get("institution_type", []) and p["institution_type"] not in s.get("institution_type", []):
        blockers.append("Your institution type may not meet the listed requirement.")
    if s.get("min_cgpa") is not None and p["cgpa"] is not None and p["cgpa"] < s["min_cgpa"]:
        blockers.append(f"Your CGPA is below the listed minimum of {s['min_cgpa']}.")
    elif s.get("min_cgpa") is not None and p["cgpa"] is None:
        gaps.append(f"Enter your CGPA to check the listed minimum of {s['min_cgpa']}.")
    if s.get("min_percentage") is not None and p["percentage"] is not None and p["percentage"] < s["min_percentage"]:
        blockers.append(f"Your percentage is below the listed minimum of {s['min_percentage']}%.")
    elif s.get("min_percentage") is not None and p["percentage"] is None:
        gaps.append(f"Enter your percentage to check the listed minimum of {s['min_percentage']}%.")
    if s.get("max_family_income") is not None:
        if p["monthly_income"] is None:
            gaps.append("Family monthly income is needed to check the published income threshold.")
        elif p["monthly_income"] > s["max_family_income"]:
            blockers.append(f"Reported family income is above the published Rs. {s['max_family_income']:,}/month threshold.")
    if s.get("fields") and not any("all disciplines" in x.lower() or "multiple fields" in x.lower() or "general education" in x.lower() for x in s.get("fields", [])) and p["field"] not in ("Other / undecided", "Other") and p["field"] not in s.get("fields", []):
        if s["id"] == "usefp_fulbright_2027" and p["field"] == "Medicine":
            blockers.append("Clinical medicine is excluded from the Fulbright Degree Programme.")
        elif s["id"] == "daad_stem_masters_2027" and p["field"] not in s.get("fields", []):
            blockers.append("Your selected field is outside the listed STEM subject areas.")
    if s.get("financial_need") and p["financial_need"] == "No":
        blockers.append("This opportunity is intended for applicants with financial need.")
    if s.get("financial_need") and p["financial_need"] == "Not sure":
        gaps.append("The scholarship committee assesses financial need; this needs official review.")
    if s.get("requires_gre") and not p["has_gre"]:
        gaps.append("GRE is listed as required; add your score/status and check the official requirements.")
    if s.get("requires_ielts") is True and not p["has_english_test"]:
        gaps.append("An English-language test is required; check which test and score the provider accepts.")
    if blockers:
        status = "Unlikely match"
    elif gaps or s.get("availability") == "Unconfirmed":
        status = "Needs verification"
    else:
        status = "Potential match"
    return status, reasons, gaps, blockers

def fmt_deadline(x):
    if not x:
        return "Not verified / not published"
    try:
        d = date.fromisoformat(x)
        return d.strftime("%d %b %Y")
    except Exception:
        return x

st.title("🎓 ScholarMatch PK")
st.subheader("Find scholarships that fit your education, circumstances and goals.")
st.write("Answer a few questions. We'll compare your profile with our curated scholarship records and explain the results.")
st.info("Prototype notice: matches are preliminary, not scholarship awards. Always confirm current rules, deadlines and availability on the official provider website.")

with st.form("student_profile"):
    st.header("Your student profile")
    c1, c2 = st.columns(2)
    with c1:
        nationality = st.selectbox("Nationality", ["Pakistani", "Other"])
        level = st.selectbox("What are you applying for?", ["Undergraduate", "Master's", "PhD", "Secondary", "Higher Secondary"])
        destination = st.selectbox("Where do you want to study?", ["Pakistan", "United States", "Germany", "China"])
        domicile = st.selectbox("Domicile", ["Sindh", "Punjab", "Khyber Pakhtunkhwa", "Balochistan", "Islamabad", "AJK", "Gilgit-Baltistan", "Other / not applicable"])
        institution_type = st.selectbox("Institution type (current or intended)", ["Public", "Private", "Partner university", "Any / not decided"])
    with c2:
        field = st.selectbox("Field of study", ["Computer Science", "Engineering", "Medicine", "Business", "Social Sciences", "Natural Sciences", "Arts and Humanities", "Other / undecided"])
        academic_status = st.selectbox("Current status", ["Planning to apply", "Admitted", "Currently enrolled", "Completed previous degree"])
        cgpa = st.number_input("CGPA (if applicable; enter 0 if unknown)", min_value=0.0, max_value=4.0, value=0.0, step=0.01)
        percentage = st.number_input("Percentage (if applicable; enter 0 if unknown)", min_value=0.0, max_value=100.0, value=0.0, step=0.5)
        income = st.number_input("Approx. total family income per month in PKR (0 if unknown/not applicable)", min_value=0, max_value=10000000, value=0, step=5000)
    financial_need = st.selectbox("Would you describe your situation as needing financial assistance?", ["Yes", "No", "Not sure"])
    has_english_test = st.checkbox("I have an IELTS/TOEFL or other accepted English-language test score")
    has_gre = st.checkbox("I have taken the GRE General Test")
    submitted = st.form_submit_button("Find my scholarships", type="primary", use_container_width=True)

if submitted:
    profile = {
        "nationality": nationality,
        "level": level,
        "study_destination": destination,
        "domicile": domicile,
        "institution_type": institution_type if institution_type != "Any / not decided" else "Any",
        "field": field,
        "academic_status": academic_status,
        "cgpa": cgpa if cgpa > 0 else None,
        "percentage": percentage if percentage > 0 else None,
        "monthly_income": income if income > 0 else None,
        "financial_need": financial_need,
        "has_english_test": has_english_test,
        "has_gre": has_gre
    }
    st.session_state["profile"] = profile

if "profile" in st.session_state:
    profile = st.session_state["profile"]
    data = load_scholarships()
    evaluated = []
    for s in data:
        status, _, gaps, blockers = assess(s, profile)
        evaluated.append((s, status, gaps, blockers))
    order = {"Potential match": 0, "Needs verification": 1, "Unlikely match": 2}
    evaluated.sort(key=lambda x: (order[x[1]], 0 if x[0]["availability"] == "Open" else 1))
    st.divider()
    st.header("Your scholarship matches")
    a, b, c = st.columns(3)
    a.metric("Potential matches", sum(x[1] == "Potential match" for x in evaluated))
    b.metric("Need verification", sum(x[1] == "Needs verification" for x in evaluated))
    c.metric("Unlikely matches", sum(x[1] == "Unlikely match" for x in evaluated))
    st.caption("Results are ranked by profile fit, not by prestige or probability of winning.")
    for s, status, gaps, blockers in evaluated:
        with st.container(border=True):
            left, right = st.columns([4, 1])
            with left:
                st.subheader(s["name"])
                st.caption(f'{s["provider"]} · {s["country"]} · {", ".join(s["level"])}')
            with right:
                st.markdown(f"**{status}**")
                st.markdown(f'Availability: **{s["availability"]}**')
            st.write(s["funding"])
            st.write(f'**Deadline:** {fmt_deadline(s.get("deadline"))}')
            st.write(f'**Eligibility overview:** {s["academic_rule"]}')
            st.write(f'**Institution rule:** {s["institution_rule"]}')
            if blockers:
                st.markdown("**Requirements that appear not to match**")
                for item in blockers:
                    st.write("• " + item)
            if gaps:
                st.markdown("**Still needs checking**")
                for item in gaps:
                    st.write("• " + item)
            with st.expander("Documents checklist"):
                for doc in s.get("documents", []):
                    st.write("☐ " + doc)
            with st.expander("Important notes and limitations"):
                for item in s.get("caveats", []):
                    st.write("• " + item)
                st.write("**Source checked:** " + s.get("source_checked", "Not recorded"))
                st.write(s.get("source_notes", ""))
            st.markdown(f'[Official scholarship information]({s["official_url"]})  ·  [Application portal]({s["application_url"]})')
    st.warning("A 'Potential match' is not confirmation of eligibility. Institutions and scholarship providers make the final decision. Verify all details before applying.")

with st.expander("How ScholarMatch works"):
    st.write("The prototype uses transparent rule-based checks for nationality, education level, destination, domicile, institution type, academic thresholds and financial-need indicators. It does not let an AI model invent or decide eligibility.")
    st.write("Some scholarships have programme-specific rules that are not yet encoded. Those records are deliberately marked 'Needs verification' or carry caveats.")
with st.expander("About this prototype's data"):
    st.write(f"{len(load_scholarships())} curated records are included. This is a starter dataset, not a complete catalogue of all scholarships.")
    st.write("Deadlines and availability are stored as dated source snapshots and must be refreshed. No automatic live scholarship scraping is claimed.")
