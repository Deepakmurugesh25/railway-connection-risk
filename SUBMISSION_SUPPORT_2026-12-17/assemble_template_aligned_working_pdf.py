from __future__ import annotations

import hashlib
import json
from pathlib import Path
from xml.sax.saxutils import escape

from pypdf import PdfReader, PdfWriter
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_JUSTIFY, TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import inch
from reportlab.pdfbase.pdfmetrics import stringWidth
from reportlab.pdfgen import canvas
from reportlab.platypus import Paragraph

ROOT = Path(__file__).resolve().parents[2]
SUPPORT = Path(__file__).resolve().parents[1] / "SUBMISSION_SUPPORT_2026-12-17"
SOURCE = ROOT / "THESIS DISSERTATION" / "Thesis_16.pdf"
OUT = Path(__file__).resolve().parents[1] / "Thesis_16_Template_Aligned_Working_Draft.pdf"
FRONT = SUPPORT / "_template_front_matter.pdf"
AUDIT = SUPPORT / "template_aligned_working_draft_audit.json"

TITLE = "Timing-Based Connection Risk in German Regional Rail: A Retrospective Machine Learning Study"
ABSTRACT = (
    "A modest delay to an arriving service can make a planned interchange infeasible, but timetable feasibility does not establish that a passenger missed a connection. "
    "This retrospective study evaluates timing-based connection-risk prediction using German regional-rail schedules and reported event records from January and February 2025. "
    "Candidate transfer opportunities were constructed under explicit timing assumptions. The existing selected Random Forest and its original 15 predictors were retained without retraining; logistic regression, Random Forest and XGBoost were compared using chronological partitions and cutoff-aware predictors. "
    "The frozen upstream-schedule Random Forest achieved average precision (AP) of 0.3938 and ROC-AUC of 0.8281 on 10,468 January test opportunities. Without retraining, it achieved AP 0.3976 and ROC-AUC 0.8254 on 70,898 February opportunities at three pilot stations. "
    "Across 562,207 additional-station opportunities, ROC-AUC was 0.8213, while precision at the original threshold fell to 6.87%, limiting threshold transfer. In a separate controlled five-minute arrival-delay scenario, 1,922 opportunities became timing-infeasible; the median additional scheduled departure gap was 60 minutes among relevant cases. "
    "A February historical counterfactual replay estimated that a risk-only policy potentially preserved 52.39% of 6,624 baseline timing failures but exceeded its pooled holding target. A timetable-aware policy preserved 48.45% within that pooled target. "
    "These are historical proxy and simulation results. No prospective real-time validation, individual passenger itineraries, implemented interventions, or realised passenger-disruption reductions were observed. The findings support further operational evaluation; they do not demonstrate passenger benefit."
)
KEYWORDS = "Railway connection risk; regional rail; Random Forest; transfer feasibility; historical replay; retrospective evaluation."

CONTENTS = [
    ("1 Introduction", 1, 0),
    ("1.1 Research background", 1, 1), ("1.2 Problem statement", 3, 1),
    ("1.3 Research motivation", 3, 1), ("1.4 Research gap", 4, 1),
    ("1.5 Research aim", 5, 1), ("1.6 Research objectives", 5, 1),
    ("1.7 Research questions", 6, 1), ("1.8 Research significance and originality", 6, 1),
    ("1.9 Scope and limitations", 7, 1), ("1.10 Dissertation structure", 7, 1),
    ("2 Foundations and background", 9, 0),
    ("2.1 Regional rail and timetables", 9, 1), ("2.2 Transfer margins and risk", 9, 1),
    ("2.3 Railway networks and upstream information", 10, 1), ("2.4 Supervised classification", 11, 1),
    ("2.5 Evaluation measures", 13, 1), ("2.6 Early warning and disruption mitigation", 14, 1),
    ("3 Related work and research gap", 15, 0),
    ("3.1 Literature search and screening", 15, 1), ("3.2 Railway delay prediction", 15, 1),
    ("3.3 Passenger connections and network-aware approaches", 17, 1),
    ("3.4 Early warning, rerouting and holding", 19, 1),
    ("3.5 Generalisation and validation", 21, 1), ("3.6 Critical synthesis and bounded contribution", 21, 1),
    ("4 Approach and research methodology", 24, 0),
    ("4.1 Design and data provenance", 24, 1), ("4.2 Preprocessing and outcome construction", 25, 1),
    ("4.3 Network construction", 27, 1), ("4.4 Cutoff-safe features and cohort selection", 29, 1),
    ("4.5 Chronological ML evaluation", 30, 1), ("4.6 Downstream scenarios and multi-horizon evaluation", 31, 1),
    ("4.7 Intervention selection and historical replay", 33, 1),
    ("4.8 Independent temporal and geographical validation", 34, 1), ("4.9 Ethics and reproducibility", 35, 1),
    ("5 Evaluation and results", 37, 0),
    ("5.1 Data characteristics and transfer vulnerability", 37, 1), ("5.2 Original model performance", 39, 1),
    ("5.3 Downstream recovery gap", 42, 1), ("5.4 Earlier prediction horizons", 45, 1),
    ("5.5 Network feature ablation", 47, 1), ("5.6 Controlled intervention comparison", 48, 1),
    ("5.7 Temporal and geographical validation", 50, 1), ("5.8 Historical disruption replay", 53, 1),
    ("6 Conclusion and future research", 57, 0),
    ("6.1 Answers to the research questions", 57, 1), ("6.2 Research contribution and implications", 58, 1),
    ("6.3 Limitations", 59, 1), ("6.4 Future research and concluding statement", 60, 1),
    ("References", 63, 0), ("Appendix A - Supplementary research figures", 65, 0),
    ("Appendix B - Evidence and reproducibility", 82, 0),
    ("List of Figures", "vii", 0), ("List of Tables and Abbreviations", "viii", 0),
]

FIGURES = [
    ("Figure 1.1. Research framework and principal findings", 2),
    ("Figure 1.2. Dissertation roadmap linking the six chapters and supporting evidence", 7),
    ("Figure 4.1. Research workflow from archival timetable records to prediction, downstream scenarios and counterfactual evaluation", 25),
    ("Figure 4.2. Historical railway subnetwork (reference period 1-7 January 2025)", 28),
    ("Figure 5.1. Class distribution among eligible timing-based outcomes", 38),
    ("Figure 5.2. Timing-based connection risk by scheduled transfer duration", 39),
    ("Figure 5.3. Average precision on the original January test cohort", 41),
    ("Figure 5.4. Primary model confusion matrix at its validation-selected threshold", 42),
    ("Figure 5.5. Controlled arrival-delay scenarios and timing-infeasible connections", 44),
    ("Figure 5.6. Conditional additional scheduled departure gaps and alternative coverage", 44),
    ("Figure 5.7. Matched-cohort average-precision differences at earlier prediction cutoffs", 46),
    ("Figure 5.8. Incremental average precision for network and upstream feature groups", 48),
    ("Figure 5.9. Potential connection preservation versus local holding cost", 50),
    ("Figure 5.10. Frozen model average precision: January test versus February pilot stations", 52),
    ("Figure 5.11. Geographical performance comparison of frozen model configurations", 53),
    ("Figure 5.12. Historical timing replay: preservation versus additional local holding", 56),
    ("Figure A.1. Test ROC curves", 65), ("Figure A.2. Test precision-recall curves", 66),
    ("Figure A.3. Reliability diagnostic for model risk scores (not calibration proof)", 67),
    ("Figure A.4. Network feature comparisons with exploratory paired intervals", 68),
    ("Figure A.5. Station performance", 68), ("Figure A.6. Validation permutation importance", 69),
    ("Figure A.7. Validation versus January test performance", 70), ("Figure A.8. Model risk-score categories", 70),
    ("Figure A.9. Station-level timing-based journey risk indicators", 71),
    ("Figure A.10. Scheduled transfer buffer and risk indicators", 71),
    ("Figure A.11. Station-level controlled arrival-delay sensitivity", 72),
    ("Figure A.12. Scheduled comparable alternative departure gaps", 72),
    ("Figure A.13. Controlled mitigation scenario comparison", 73),
    ("Figure A.14. Potential connection preservation under tested holding policies", 73),
    ("Figure A.15. Local holding cost and preservation trade-off", 74),
    ("Figure A.16. Native-cohort model average precision across prediction horizons", 74),
    ("Figure A.17. Feature ablation average-precision comparisons", 75),
    ("Figure A.18. Validation budget transfer to January test scenarios", 75),
    ("Figure A.19. Additional-station primary model performance by station identifier", 76),
    ("Figure A.20. Historical replay holding budgets and realised mean local holds", 76),
    ("Figure A.21. Arrival delay risk", 77), ("Figure A.22. Station risk", 77),
    ("Figure A.23. Platform risk", 78), ("Figure A.24. Hourly risk", 78),
    ("Figure A.25. Daily risk", 79), ("Figure A.26. Train category risk", 79),
    ("Figure A.27. Sensitivity to assumed minimum transfer time", 80),
    ("Figure A.28. Historical railway network station centrality", 81),
]

TABLES = [
    ("Table 1.1. Proposed research-question alignment", 8),
    ("Table 2.1. Concepts and evaluation measures", 14),
    ("Table 3.1. Literature comparison register", 23),
    ("Table 4.1. Sample selection and partitions", 36),
    ("Table 4.2. Original feature configurations", 36),
    ("Table 5.1. Primary model performance across cohorts", 42),
    ("Table 5.2. Prediction horizon coverage", 46),
    ("Table 5.3. Phase 19 feature-ablation comparison (test AP)", 48),
    ("Table 5.4. Five-minute controlled intervention comparison", 50),
    ("Table 5.5. Historical replay policy results", 55),
    ("Table 6.1. Limitations and future validation", 62),
    ("Table B.1. Source and evidence register", 82),
]
ABBREVIATIONS = [
    ("AP", "Average precision"), ("AUC", "Area under the ROC curve"),
    ("EVA", "Railway station identifier in source data"), ("F1", "Harmonic mean of precision and recall"),
    ("ML", "Machine learning"), ("RF", "Random Forest"),
    ("ROC", "Receiver operating characteristic"), ("SHA256", "Cryptographic file digest"),
    ("XGBoost", "Extreme gradient boosting"),
]

W, H = A4
LEFT, RIGHT = 72, W - 72

def style(name, font="Times-Roman", size=11, leading=15, align=TA_LEFT, **kwargs):
    return ParagraphStyle(name, fontName=font, fontSize=size, leading=leading, alignment=align, **kwargs)

S_TITLE = style("body-title", "Times-Bold", 15, 19, TA_CENTER, spaceAfter=8)
S_H1 = style("h1", "Times-Bold", 18, 22, TA_LEFT, spaceBefore=5, spaceAfter=16)
S_BODY = style("body", "Times-Roman", 11, 15.3, TA_JUSTIFY, firstLineIndent=18, spaceAfter=8)
S_SMALL = style("small", "Times-Roman", 9.5, 12.5, TA_LEFT, spaceAfter=7)
S_NOTE = style("note", "Times-Italic", 9, 12, TA_LEFT, textColor=colors.HexColor("#555555"), spaceAfter=7)

def draw_para(c, text, x, top, width, st):
    p = Paragraph(text, st)
    _, ph = p.wrap(width, H)
    p.drawOn(c, x, top - ph)
    return top - ph

def roman_footer(c, label):
    c.setFont("Times-Roman", 10)
    c.drawCentredString(W / 2, 33, label)

def draw_heading(c, heading, top=H-76):
    draw_para(c, escape(heading), LEFT, top, RIGHT-LEFT, S_H1)

def draw_title_page(c):
    c.setFont("Times-Roman", 16)
    c.drawCentredString(W/2, H-130, "GISMA University of Applied Sciences")
    c.setFont("Times-Roman", 13)
    c.drawCentredString(W/2, H-157, "Department of Computer Science")
    c.setStrokeColor(colors.black)
    c.setLineWidth(0.7)
    c.line(LEFT, H-214, RIGHT, H-214)
    title_style = style("cover-title", "Times-Bold", 19, 25, TA_CENTER)
    y = draw_para(c, escape(TITLE), LEFT+22, H-244, RIGHT-LEFT-44, title_style)
    c.line(LEFT, y-18, RIGHT, y-18)
    c.setFont("Times-Roman", 14)
    c.drawCentredString(W/2, y-57, "Researcher")
    c.setFont("Times-Roman", 11)
    c.drawCentredString(W/2, y-115, "Submitted in partial fulfillment of the requirements for the degree of")
    c.setFont("Times-Bold", 12)
    c.drawCentredString(W/2, y-139, "Masters in Data Science, AI and Digital Science")
    c.setFont("Times-Roman", 11)
    c.drawCentredString(W/2, y-165, "Supervisor: not stated in the source manuscript")
    c.drawCentredString(W/2, y-191, "M599 Master’s Dissertation")
    c.drawCentredString(W/2, y-217, "December 2026")
    c.setFillColor(colors.HexColor("#8b1e1e"))
    c.setFont("Times-Bold", 9)
    c.drawCentredString(W/2, 83, "WORKING COPY - author declarations, literature checks and approval status remain unresolved")
    c.setFillColor(colors.black)
    c.showPage()

def draw_abstract(c):
    draw_para(c, escape(TITLE), LEFT, H-82, RIGHT-LEFT, style("abstract-title", "Times-Bold", 12.5, 16, TA_CENTER, spaceAfter=5))
    draw_heading(c, "Abstract", top=H-144)
    y = draw_para(c, escape(ABSTRACT), LEFT, H-194, RIGHT-LEFT, S_BODY)
    draw_para(c, "<b>Keywords:</b> " + escape(KEYWORDS), LEFT, y-15, RIGHT-LEFT, style("keywords", "Times-Roman", 10, 13, TA_LEFT))
    roman_footer(c, "ii")
    c.showPage()

def draw_declaration(c):
    draw_heading(c, "Declaration of Originality")
    text = (
        "<b>Author declaration pending.</b> This working copy does not make a declaration of independent authorship, "
        "and it does not claim ethics approval or permission for AI use. The source manuscript states that AI assistance "
        "was used in developing and editing the review draft. Whether this use is permitted by the current assessment "
        "rules, and the prescribed authorship declaration, have not been verified. Ethics approval is also not verified "
        "in the reviewed materials."
    )
    y = draw_para(c, text, LEFT, H-145, RIGHT-LEFT, S_BODY)
    draw_para(c,
              "Before submission, replace this note with the university's exact required declaration and complete it truthfully. "
              "Add a signature or date only if the official form requires it and only after the candidate personally verifies it. "
              "This page is a working placeholder, not a signed declaration or evidence of approval.",
              LEFT, y-25, RIGHT-LEFT, S_BODY)
    roman_footer(c, "iii")
    c.showPage()

def draw_acknowledgements(c):
    draw_heading(c, "Acknowledgments")
    text = (
        "I would like to thank my supervisor for the guidance and constructive feedback provided throughout the dissertation supervision meetings, "
        "which helped clarify the research scope and improve the presentation of this study."
    )
    draw_para(c, escape(text), LEFT, H-145, RIGHT-LEFT, S_BODY)
    roman_footer(c, "iv")
    c.showPage()

def draw_dedication(c):
    draw_heading(c, "Dedication")
    draw_para(c, "<i>No dedication text was present in the source manuscript. Add your own text or remove this optional page.</i>",
              LEFT, H-145, RIGHT-LEFT, S_NOTE)
    roman_footer(c, "v")
    c.showPage()

def draw_contents(c):
    draw_heading(c, "Contents")
    y = H - 113
    right = RIGHT
    for label, page, indent in CONTENTS:
        bold = indent == 0
        font = "Times-Bold" if bold else "Times-Roman"
        size = 9.0 if indent else 9.3
        x = LEFT + (14 if indent else 0)
        text = label
        page_text = str(page)
        max_text = right - x - 34
        tw = stringWidth(text, font, size)
        if tw > max_text:
            text = text[:max(1, int(len(text) * max_text / tw) - 2)] + "..."
            tw = stringWidth(text, font, size)
        c.setFont(font, size)
        c.drawString(x, y, text)
        c.drawRightString(right, y, page_text)
        dots = max(0, int((right - x - tw - stringWidth(page_text, font, size) - 7) / stringWidth(".", font, size)))
        if dots:
            c.drawString(x + tw + 3, y, "." * dots)
        y -= 11.2 if bold else 10.6
    roman_footer(c, "vi")
    c.showPage()

def draw_index_entry(c, label, page, y, size=8.2, leading=10.4):
    font = "Times-Roman"
    x = LEFT
    page_text = str(page)
    text_width = RIGHT - LEFT - 39
    st = style("index-entry", font, size, leading, TA_LEFT)
    p = Paragraph(escape(label), st)
    _, ph = p.wrap(text_width, H)
    p.drawOn(c, x, y-ph)
    c.setFont(font, size)
    c.drawRightString(RIGHT, y-leading, page_text)
    raw_width = stringWidth(label, font, size)
    if ph <= leading + 1 and raw_width < text_width-8:
        dotw = stringWidth(".", font, size)
        n = max(0, int((text_width - raw_width - 6) / dotw))
        c.drawString(x+raw_width+3, y-leading, "."*n)
    return y - max(ph, leading) - 1.0

def draw_figures(c):
    draw_heading(c, "List of Figures")
    y = H - 111
    for label, page in FIGURES:
        y = draw_index_entry(c, label, page, y)
    roman_footer(c, "vii")
    c.showPage()

def draw_tables(c):
    draw_heading(c, "List of Tables")
    y = H - 110
    for label, page in TABLES:
        y = draw_index_entry(c, label, page, y, size=9, leading=11.2)
    y -= 20
    c.setFont("Times-Bold", 15)
    c.drawString(LEFT, y, "List of Abbreviations")
    y -= 28
    for term, meaning in ABBREVIATIONS:
        c.setFont("Times-Bold", 9.5)
        c.drawString(LEFT, y, term)
        c.setFont("Times-Roman", 9.5)
        c.drawString(LEFT+72, y, meaning)
        y -= 16
    roman_footer(c, "viii")
    c.showPage()

def make_front_matter():
    c = canvas.Canvas(str(FRONT), pagesize=A4, pageCompression=1)
    c.setTitle("Template-aligned front matter - working copy")
    draw_title_page(c)
    draw_abstract(c)
    draw_declaration(c)
    draw_acknowledgements(c)
    draw_dedication(c)
    draw_contents(c)
    draw_figures(c)
    draw_tables(c)
    c.save()

def make_footer_overlay(width, height, printed_page, update_table=False):
    from io import BytesIO
    buf = BytesIO()
    c = canvas.Canvas(buf, pagesize=(width, height), pageCompression=1)
    # Cover the original centered footer numeral while leaving the body layout untouched.
    c.setFillColor(colors.white)
    c.rect(width/2-22, 29, 44, 20, fill=1, stroke=0)
    c.setFillColor(colors.black)
    c.setFont("Times-Roman", 10)
    c.drawCentredString(width/2, 34, str(printed_page))
    if update_table:
        # Replace the misleading "Reduction" header with a timing-proxy label.
        c.setFillColor(colors.HexColor("#e5e5e5"))
        c.rect(248.5, 422.7, 88.8, 12.6, fill=1, stroke=0)
        c.setStrokeColor(colors.HexColor("#777777"))
        c.setLineWidth(0.35)
        c.rect(248.5, 422.7, 88.8, 12.6, fill=0, stroke=1)
        c.setFillColor(colors.black)
        c.setFont("Times-Bold", 7.2)
        c.drawString(251.0, 426.5, "Proxy preserved (%)")
    c.save()
    buf.seek(0)
    return PdfReader(buf).pages[0]

def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024*1024), b""):
            h.update(chunk)
    return h.hexdigest()

def main():
    SUPPORT.mkdir(parents=True, exist_ok=True)
    make_front_matter()
    source = PdfReader(str(SOURCE))
    front = PdfReader(str(FRONT))
    writer = PdfWriter()
    for page in front.pages:
        writer.add_page(page)
    for source_index in range(5, len(source.pages)):
        page = source.pages[source_index]
        old_printed_page = source_index + 1
        new_printed_page = old_printed_page - 5
        overlay = make_footer_overlay(float(page.mediabox.width), float(page.mediabox.height),
                                      new_printed_page, update_table=(old_printed_page == 60))
        page.merge_page(overlay, over=True)
        writer.add_page(page)
    writer.add_metadata({
        "/Title": "Timing-Based Connection Risk in German Regional Rail - Working Draft",
        "/Author": "Researcher",
        "/Subject": "Template-aligned working copy; author declarations and source verification remain open",
        "/Creator": "Evidence-preserving PDF assembly from Thesis_16.pdf",
    })
    with OUT.open("wb") as f:
        writer.write(f)

    check = PdfReader(str(OUT))
    page_text = [p.extract_text() or "" for p in check.pages]
    expected_front = ["GISMA University", "Abstract", "Declaration of Originality", "Acknowledgments",
                      "Dedication", "Contents", "List of Figures", "List of Tables"]
    image_counts = []
    for p in check.pages[8:]:
        try:
            image_counts.append(len(p.images))
        except Exception:
            image_counts.append(None)
    audit = {
        "source_pdf": str(SOURCE), "output_pdf": str(OUT), "source_sha256": sha256(SOURCE),
        "output_sha256": sha256(OUT), "source_pages": len(source.pages),
        "front_matter_pages": len(front.pages), "body_pages_retained": len(check.pages)-8,
        "output_pages": len(check.pages), "front_matter_headings_found": {
            heading: heading in page_text[i] for i, heading in enumerate(expected_front)
        },
        "first_body_page_number_visible_text": page_text[8].splitlines()[-1].strip() if page_text[8].splitlines() else "",
        "table_5_5_page_text_contains_proxy_label": "Proxy preserved (%)" in page_text[62],
        "source_body_image_counts": [len(p.images) for p in source.pages[5:]],
        "output_body_image_counts": image_counts,
        "limitations": [
            "PDF-only assembly; no editable thesis DOCX was present in the authorized folders.",
            "Body text, graphics and tables are retained from the source PDF; only the visible page numbers and Table 5.5 column header are overlaid.",
            "The originality declaration page is an explicit placeholder, not a signed declaration or approval.",
            "This is a working draft, not submission-ready; literature verification and AI/ethics status remain unresolved.",
        ],
    }
    AUDIT.write_text(json.dumps(audit, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps({k: audit[k] for k in ("source_pages", "front_matter_pages", "body_pages_retained", "output_pages", "front_matter_headings_found", "table_5_5_page_text_contains_proxy_label")}, indent=2))
    print(OUT)
    print(AUDIT)

if __name__ == "__main__":
    main()
