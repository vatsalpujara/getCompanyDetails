import io
import json
import os
from datetime import datetime
from pathlib import Path
from typing import List
from urllib.parse import urlparse

import pandas as pd
import requests
import streamlit as st
import streamlit.components.v1 as components
from fpdf import FPDF

from agent import research_company

st.set_page_config(
    page_title="FuelON Bharat — Company Research & Qualification Agent",
    page_icon="🔍",
    layout="wide",
)

HISTORY_FILE = Path("history.json")


def _extract_company_domain(brief: dict) -> str:
    # Check source URLs first in case the company isn't using <name>.com
    candidates = []
    ev = brief.get("classification", {}).get("evidence", {})
    if ev.get("source_url"):
        candidates.append(ev["source_url"])
    for key in ("summary", "size", "locations", "recent_news"):
        u = brief.get("profile", {}).get(key, {}).get("source_url")
        if u:
            candidates.append(u)

    name = (brief.get("company_name") or "").strip().lower()
    slug = "".join(ch for ch in name if ch.isalnum())

    for url in candidates:
        host = (urlparse(url).netloc or "").lower().removeprefix("www.")
        if slug and slug in host.replace(".", ""):
            return host

    return f"{slug}.com" if slug else ""


def get_company_logo_url(brief: dict) -> str:
    domain = _extract_company_domain(brief)
    if not domain:
        return ""
    return f"https://icons.duckduckgo.com/ip3/{domain}.ico"


def load_history() -> List[dict]:
    if HISTORY_FILE.exists():
        try:
            return json.loads(HISTORY_FILE.read_text(encoding="utf-8"))
        except Exception:
            return []
    return []


def save_history(items: List[dict]) -> None:
    HISTORY_FILE.write_text(json.dumps(items[:30], indent=2, ensure_ascii=False), encoding="utf-8")


def clean_pdf_text(text: str) -> str:
    # fpdf2 core fonts use latin-1; replace unsupported unicode cleanly
    return (text or "").encode("latin-1", errors="replace").decode("latin-1")


def _safe_pdf_piece(text: str) -> str:
    cleaned = (text or "").encode("latin-1", errors="replace").decode("latin-1")
    # Break any long unbroken token (like a long URL) every 55 chars so fpdf2 can wrap cleanly
    parts = []
    for token in cleaned.split(" "):
        if len(token) > 55:
            chunks = [token[i : i + 55] for i in range(0, len(token), 55)]
            parts.append(" ".join(chunks))
        else:
            parts.append(token)
    return " ".join(parts)


def _set_confidence_color(pdf: FPDF, confidence: str) -> None:
    conf = (confidence or "").strip().lower()
    if conf == "verified":
        pdf.set_text_color(21, 128, 61)    # Green
    elif conf == "inferred":
        pdf.set_text_color(180, 83, 9)    # Amber/Orange
    else:
        pdf.set_text_color(107, 114, 128)  # Gray


def _pdf_line_with_tag(pdf: FPDF, prefix: str, value: str, confidence: str = "", url: str = "") -> None:
    pdf.set_x(pdf.l_margin)
    pdf.set_font("Helvetica", "B", 10)
    pdf.set_text_color(30, 41, 59)
    pdf.write(6, _safe_pdf_piece(prefix + " "))

    pdf.set_font("Helvetica", "", 10)
    pdf.set_text_color(15, 23, 42)
    pdf.write(6, _safe_pdf_piece(value))

    if confidence:
        pdf.write(6, " ")
        pdf.set_font("Helvetica", "B", 10)
        _set_confidence_color(pdf, confidence)
        pdf.write(6, _safe_pdf_piece(f"[{confidence}]"))

    pdf.ln(6)

    if url:
        pdf.set_x(pdf.l_margin + 4)
        pdf.set_font("Helvetica", "I", 8.5)
        pdf.set_text_color(37, 99, 235)
        pdf.multi_cell(pdf.epw - 4, 5, _safe_pdf_piece(f"Source: {url}"))
        pdf.ln(1)


def _pdf_section_header(pdf: FPDF, title: str) -> None:
    pdf.ln(3)
    pdf.set_x(pdf.l_margin)
    pdf.set_fill_color(239, 246, 255)
    pdf.set_text_color(30, 58, 138)
    pdf.set_font("Helvetica", "B", 11)
    pdf.cell(pdf.epw, 7, _safe_pdf_piece(f"  {title}"), ln=True, fill=True)
    pdf.ln(1.5)


def build_pdf_bytes(brief: dict) -> bytes:
    pdf = FPDF()
    pdf.set_margins(12, 12, 12)
    pdf.set_auto_page_break(auto=True, margin=12)
    pdf.add_page()

    # Top colored banner
    pdf.set_fill_color(15, 23, 42)
    pdf.set_text_color(255, 255, 255)
    pdf.set_font("Helvetica", "B", 15)
    pdf.cell(
        pdf.epw,
        11,
        _safe_pdf_piece(f"  {brief.get('company_name', 'Company')} - Qualification Brief"),
        ln=True,
        fill=True,
    )
    pdf.ln(2)

    cls = brief.get("classification", {})
    ev = cls.get("evidence", {})
    prof = brief.get("profile", {})

    _pdf_section_header(pdf, "1. B2B / B2C Classification")
    _pdf_line_with_tag(
        pdf,
        "Business Model:",
        cls.get("model", "Not found"),
        confidence=ev.get("confidence", ""),
    )
    _pdf_line_with_tag(
        pdf,
        "Evidence:",
        ev.get("value", ""),
        confidence=ev.get("confidence", ""),
        url=ev.get("source_url", ""),
    )

    _pdf_section_header(pdf, "2. Company Profile")
    for label, key in [
        ("Summary:", "summary"),
        ("Size:", "size"),
        ("Locations:", "locations"),
        ("Recent News:", "recent_news"),
    ]:
        item = prof.get(key, {})
        _pdf_line_with_tag(
            pdf,
            label,
            item.get("value", "Not found"),
            confidence=item.get("confidence", ""),
            url=item.get("source_url", ""),
        )

    _pdf_section_header(pdf, "3. Competitors")
    for c in brief.get("competitors", []):
        _pdf_line_with_tag(
            pdf,
            "-",
            c.get("value", ""),
            confidence=c.get("confidence", ""),
            url=c.get("source_url", ""),
        )

    _pdf_section_header(pdf, "4. Decision Makers")
    for d in brief.get("decision_makers", []):
        _pdf_line_with_tag(
            pdf,
            "-",
            d.get("value", ""),
            confidence=d.get("confidence", ""),
            url=d.get("source_url", ""),
        )

    prep = brief.get("meeting_prep", {})
    _pdf_section_header(pdf, "5. Tailored Meeting Prep")
    pdf.set_font("Helvetica", "B", 10)
    pdf.set_text_color(30, 41, 59)
    pdf.set_x(pdf.l_margin)
    pdf.multi_cell(pdf.epw, 6, "Discovery Questions:")

    pdf.set_font("Helvetica", "", 10)
    pdf.set_text_color(15, 23, 42)
    for i, q in enumerate(prep.get("discovery_questions", []), 1):
        pdf.set_x(pdf.l_margin + 2)
        pdf.multi_cell(pdf.epw - 2, 6, _safe_pdf_piece(f"{i}. {q}"))

    pdf.ln(1.5)
    pdf.set_font("Helvetica", "B", 10)
    pdf.set_text_color(30, 41, 59)
    pdf.set_x(pdf.l_margin)
    pdf.multi_cell(pdf.epw, 6, "Objections & Responses:")

    for obj in prep.get("objections", []):
        pdf.set_x(pdf.l_margin + 2)
        pdf.set_font("Helvetica", "B", 9.5)
        pdf.set_text_color(185, 28, 28)  # Crimson for objection
        pdf.multi_cell(pdf.epw - 2, 5.5, _safe_pdf_piece(f"Objection: {obj.get('objection', '')}"))

        pdf.set_x(pdf.l_margin + 4)
        pdf.set_font("Helvetica", "", 9.5)
        pdf.set_text_color(21, 128, 61)  # Green for suggested response
        pdf.multi_cell(pdf.epw - 4, 5.5, _safe_pdf_piece(f"Response: {obj.get('response', '')}"))
        pdf.ln(1)

    out = pdf.output()
    return bytes(out) if isinstance(out, (bytes, bytearray)) else str(out).encode("latin-1")


def build_csv_bytes(brief: dict) -> bytes:
    cls = brief.get("classification", {})
    ev = cls.get("evidence", {})
    prof = brief.get("profile", {})
    comp_str = " | ".join([c.get("value", "") for c in brief.get("competitors", [])])
    dm_str = " | ".join([d.get("value", "") for d in brief.get("decision_makers", [])])
    q_str = " | ".join(brief.get("meeting_prep", {}).get("discovery_questions", []))

    df = pd.DataFrame(
        [
            {
                "company_name": brief.get("company_name", ""),
                "business_model": cls.get("model", ""),
                "classification_evidence": ev.get("value", ""),
                "classification_confidence": ev.get("confidence", ""),
                "classification_source": ev.get("source_url", ""),
                "summary": prof.get("summary", {}).get("value", ""),
                "size": prof.get("size", {}).get("value", ""),
                "locations": prof.get("locations", {}).get("value", ""),
                "recent_news": prof.get("recent_news", {}).get("value", ""),
                "competitors": comp_str,
                "decision_makers": dm_str,
                "discovery_questions": q_str,
            }
        ]
    )
    buf = io.StringIO()
    df.to_csv(buf, index=False)
    return buf.getvalue().encode("utf-8")


def format_whatsapp_summary(brief: dict) -> str:
    cls = brief.get("classification", {})
    prof = brief.get("profile", {})
    prep = brief.get("meeting_prep", {})

    comps = ", ".join([c.get("value", "") for c in brief.get("competitors", [])[:3]]) or "Not found"
    dms = ", ".join([d.get("value", "") for d in brief.get("decision_makers", [])[:2]]) or "Not found"
    qs = prep.get("discovery_questions", [])
    q_lines = "\n".join([f"  {i+1}. {q}" for i, q in enumerate(qs[:3])]) or "  N/A"

    return (
        f"🏢 *{brief.get('company_name')}* | Model: *{cls.get('model', 'N/A')}*\n"
        f"━━━━━━━━━━━━━━━━━━━━\n"
        f"📌 *Summary:* {prof.get('summary', {}).get('value', 'N/A')}\n"
        f"👥 *Size:* {prof.get('size', {}).get('value', 'Not found')}\n"
        f"📍 *Locations:* {prof.get('locations', {}).get('value', 'Not found')}\n"
        f"⚔️ *Competitors:* {comps}\n"
        f"👔 *Decision-Makers:* {dms}\n\n"
        f"🎯 *Discovery Questions:*\n{q_lines}\n\n"
        f"🔗 *Source:* {cls.get('evidence', {}).get('source_url', 'N/A')}"
    )


def send_whatsapp_message(to_phone: str, message: str) -> dict:
    token = os.getenv("WHATSAPP_TOKEN", "").strip()
    phone_id = os.getenv("WHATSAPP_PHONE_ID", "").strip()
    if not token or not phone_id:
        return {
            "mode": "Simulator (No Meta token configured)",
            "to": to_phone,
            "delivered": True,
            "message_preview": message,
        }
    url = f"https://graph.facebook.com/v20.0/{phone_id}/messages"
    headers = {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}
    payload = {
        "messaging_product": "whatsapp",
        "to": to_phone,
        "type": "text",
        "text": {"body": message},
    }
    resp = requests.post(url, headers=headers, json=payload, timeout=15)
    return {"mode": "Meta WhatsApp Cloud API", "status_code": resp.status_code, "response": resp.json()}


def render_fact(label: str, fact: dict) -> None:
    val = fact.get("value", "Not found")
    url = fact.get("source_url", "")
    conf = fact.get("confidence", "Not found")
    st.markdown(f"**{label}:** {val}  `[{conf}]`")
    if url:
        st.caption(f"Source: {url}")


def render_brief(brief: dict, idx: int = 0):
    col_logo, col_title, col_badge = st.columns([0.55, 2.45, 1])

    with col_logo:
        logo_url = get_company_logo_url(brief)
        domain = _extract_company_domain(brief)
        if logo_url:
            try:
                st.image(logo_url, width=52)
                st.caption(f"Logo: `{domain}` (Inferred / Unverified)")
            except Exception:
                st.caption("Logo: Not found")

    with col_title:
        st.subheader(brief.get("company_name", "Company"))

    with col_badge:
        model = brief.get("classification", {}).get("model", "Not found")
        st.info(f"Model: **{model}**")

    # Exports & WhatsApp Outbound
    c1, c2, c3, c4 = st.columns(4)
    c1.download_button(
        "Download JSON",
        data=json.dumps(brief, indent=2, ensure_ascii=False),
        file_name=f"{brief.get('company_name', 'brief')}.json",
        mime="application/json",
        key=f"json_{idx}_{brief.get('company_name')}",
    )
    c2.download_button(
        "Download CSV",
        data=build_csv_bytes(brief),
        file_name=f"{brief.get('company_name', 'brief')}.csv",
        mime="text/csv",
        key=f"csv_{idx}_{brief.get('company_name')}",
    )
    c3.download_button(
        "Download PDF",
        data=build_pdf_bytes(brief),
        file_name=f"{brief.get('company_name', 'brief')}.pdf",
        mime="application/pdf",
        key=f"pdf_{idx}_{brief.get('company_name')}",
    )
    if c4.button("Send to WhatsApp", key=f"wa_send_{idx}_{brief.get('company_name')}"):
        target = st.session_state.get("wa_phone", "") or "Not provided"
        res = send_whatsapp_message(target, format_whatsapp_summary(brief))
        st.success("WhatsApp brief dispatched!")
        st.json(res)

    st.markdown("#### 1. B2B / B2C Classification & Evidence")
    render_fact("Evidence", brief.get("classification", {}).get("evidence", {}))

    st.markdown("#### 2. Profile, Competitors & Decision-Makers")
    prof = brief.get("profile", {})
    p1, p2 = st.columns(2)
    with p1:
        render_fact("What They Do", prof.get("summary", {}))
        render_fact("Company Size", prof.get("size", {}))
    with p2:
        render_fact("Locations", prof.get("locations", {}))
        render_fact("Recent News", prof.get("recent_news", {}))

    st.markdown("**Key Competitors**")
    for comp in brief.get("competitors", []):
        render_fact("Competitor", comp)

    st.markdown("**Decision-Makers / Contacts**")
    for dm in brief.get("decision_makers", []):
        render_fact("Contact", dm)

    st.markdown("#### 3. Tailored Meeting Prep")
    prep = brief.get("meeting_prep", {})
    st.markdown("**Discovery Questions**")
    for q in prep.get("discovery_questions", []):
        st.markdown(f"- {q}")

    st.markdown("**Likely Objections & Suggested Responses**")
    for item in prep.get("objections", []):
        st.markdown(f"- **Objection:** {item.get('objection', '')}\n  - **Response:** {item.get('response', '')}")


# Session state setup
if "history" not in st.session_state:
    st.session_state.history = load_history()
if "active_briefs" not in st.session_state:
    st.session_state.active_briefs = []

st.title("Autonomous Company Research & Qualification Agent")
st.caption("Live Web Search • Hallucination Guard • Batch CSV (up to 5) • PDF/CSV/JSON Export • WhatsApp API / Simulator")

# Input controls
tab_single, tab_batch, tab_wa, tab_hist = st.tabs(
    ["Single Company", "Batch CSV (Up to 5)", "WhatsApp Webhook Simulator", "Saved History"]
)

with tab_single:
    company_input = st.text_input("Company Name", placeholder="e.g., Razorpay, Zomato, Zepto")
    if st.button("Generate Brief", type="primary"):
        if not company_input.strip():
            st.warning("Please enter a company name.")
        else:
            with st.spinner(f"Researching {company_input.strip()}..."):
                brief = research_company(company_input.strip())
                brief["generated_at"] = datetime.now().strftime("%Y-%m-%d %H:%M")
                st.session_state.active_briefs = [brief]
                st.session_state.history = [brief] + st.session_state.history
                save_history(st.session_state.history)

with tab_batch:
    uploaded_file = st.file_uploader("Upload CSV with company names (max 5 rows)", type=["csv"])
    companies_from_csv = []
    if uploaded_file is not None:
        df = pd.read_csv(uploaded_file, header=None)
        raw_items = [str(x).strip() for x in df.iloc[:, 0].dropna().tolist() if str(x).strip()]
        if raw_items and raw_items[0].lower() in {"company", "company_name", "companies", "name"}:
            raw_items = raw_items[1:]
        companies_from_csv = raw_items[:5]
        st.write("Companies to process (up to 5):")
        st.json(companies_from_csv)

    if st.button("Run Batch Research", type="primary", disabled=len(companies_from_csv) == 0):
        results = []
        progress = st.progress(0)
        for i, name in enumerate(companies_from_csv):
            with st.spinner(f"Researching ({i+1}/{len(companies_from_csv)}): {name}..."):
                b = research_company(name)
                b["generated_at"] = datetime.now().strftime("%Y-%m-%d %H:%M")
                results.append(b)
            progress.progress((i + 1) / len(companies_from_csv))
        st.session_state.active_briefs = results
        st.session_state.history = results + st.session_state.history
        save_history(st.session_state.history)

with tab_wa:
    st.markdown("### WhatsApp Cloud API & Inbound Webhook Simulator")
    st.text_input(
        "Target WhatsApp Phone Number (with country code)",
        value="",
        placeholder="e.g., 910123456789",
        key="wa_phone",
    )
    sim_company = st.text_input("Simulate Incoming WhatsApp Message (Company Name)", placeholder="e.g., Delhivery")
    if st.button("Simulate Incoming WhatsApp Lookup"):
        if sim_company.strip():
            with st.spinner(f"Webhook received '{sim_company.strip()}'. Generating brief..."):
                b = research_company(sim_company.strip())
                b["generated_at"] = datetime.now().strftime("%Y-%m-%d %H:%M")
                st.session_state.history = [b] + st.session_state.history
                save_history(st.session_state.history)
                reply_msg = format_whatsapp_summary(b)
                dispatch = send_whatsapp_message(st.session_state.wa_phone, reply_msg)
                st.success("Simulated WhatsApp reply generated!")
                st.code(reply_msg, language="markdown")
                st.json(dispatch)

with tab_hist:
    st.markdown(f"### Past Briefs ({len(st.session_state.history)})")
    if st.button("Clear History"):
        st.session_state.history = []
        st.session_state.pop("selected_history_brief", None)
        save_history([])
        st.rerun()

    for i, item in enumerate(st.session_state.history):
        col_a, col_b = st.columns([4, 1])
        col_a.write(
            f"**{item.get('company_name')}** — {item.get('classification', {}).get('model', 'N/A')} "
            f"({item.get('generated_at', '')})"
        )
        if col_b.button("Open Brief", key=f"open_hist_{i}"):
            st.session_state.selected_history_brief = item
            st.session_state.scroll_to_history_brief = True

    if st.session_state.get("selected_history_brief"):
        st.markdown('<div id="history-brief-view"></div>', unsafe_allow_html=True)
        render_brief(st.session_state.selected_history_brief, idx=999)
        if st.session_state.pop("scroll_to_history_brief", False):
            components.html(
                """
                <script>
                    const target = window.parent.document.getElementById("history-brief-view");
                    if (target) {
                        target.scrollIntoView({ behavior: "smooth", block: "start" });
                    }
                </script>
                """,
                height=0,
            )

# Display active briefs
for idx, brief in enumerate(st.session_state.active_briefs):
    render_brief(brief, idx=idx)
