from pathlib import Path
from docx import Document
from docx.shared import Inches, Pt
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.section import WD_SECTION
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_JUSTIFY, TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import inch
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer
from xml.sax.saxutils import escape

OUT = Path(__file__).resolve().parent
OUT.mkdir(parents=True, exist_ok=True)

title = "Timing-Based Connection Risk in German Regional Rail: A Retrospective Machine Learning Study"
abstract = (
    "A modest delay to an arriving service can make a planned interchange infeasible, but timetable feasibility does not establish that a passenger missed a connection. "
    "This retrospective study evaluates timing-based connection-risk prediction using German regional-rail schedules and reported event records from January and February 2025. "
    "Candidate transfer opportunities were constructed under explicit timing assumptions. The existing selected Random Forest and its original 15 predictors were retained without retraining; logistic regression, Random Forest and XGBoost were compared using chronological partitions and cutoff-aware predictors. "
    "The frozen upstream-schedule Random Forest achieved average precision (AP) of 0.3938 and ROC-AUC of 0.8281 on 10,468 January test opportunities. Without retraining, it achieved AP 0.3976 and ROC-AUC 0.8254 on 70,898 February opportunities at three pilot stations. "
    "Across 562,207 additional-station opportunities, ROC-AUC was 0.8213, while precision at the original threshold fell to 6.87%, limiting threshold transfer. In a separate controlled five-minute arrival-delay scenario, 1,922 opportunities became timing-infeasible; the median additional scheduled departure gap was 60 minutes among relevant cases. "
    "A February historical counterfactual replay estimated that a risk-only policy potentially preserved 52.39% of 6,624 baseline timing failures but exceeded its pooled holding target. A timetable-aware policy preserved 48.45% within that pooled target. "
    "These are historical proxy and simulation results. No prospective real-time validation, individual passenger itineraries, implemented interventions, or realised passenger-disruption reductions were observed. The findings support further operational evaluation; they do not demonstrate passenger benefit."
)
keywords = "Railway connection risk; regional rail; Random Forest; transfer feasibility; historical replay; retrospective evaluation."

doc = Document()
sec = doc.sections[0]
sec.page_width = Inches(8.27)
sec.page_height = Inches(11.69)
sec.top_margin = Inches(1.0)
sec.bottom_margin = Inches(0.9)
sec.left_margin = Inches(1.0)
sec.right_margin = Inches(1.0)

normal = doc.styles["Normal"]
normal.font.name = "Times New Roman"
normal._element.rPr.rFonts.set(qn("w:eastAsia"), "Times New Roman")
normal.font.size = Pt(11)
normal.paragraph_format.line_spacing = 1.15
normal.paragraph_format.space_after = Pt(8)

p = doc.add_paragraph()
p.alignment = WD_ALIGN_PARAGRAPH.CENTER
p.paragraph_format.space_after = Pt(10)
r = p.add_run(title)
r.bold = True
r.font.name = "Times New Roman"
r.font.size = Pt(13)

p = doc.add_paragraph()
p.alignment = WD_ALIGN_PARAGRAPH.LEFT
p.paragraph_format.space_before = Pt(12)
p.paragraph_format.space_after = Pt(14)
r = p.add_run("Abstract")
r.bold = True
r.font.name = "Times New Roman"
r.font.size = Pt(17)

p = doc.add_paragraph(abstract)
p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
p.paragraph_format.first_line_indent = Inches(0.25)

p = doc.add_paragraph()
p.paragraph_format.space_before = Pt(8)
p.paragraph_format.space_after = Pt(0)
r = p.add_run("Keywords: ")
r.bold = True
p.add_run(keywords)

footer = sec.footer.paragraphs[0]
footer.alignment = WD_ALIGN_PARAGRAPH.CENTER
fr = footer.add_run("ii")
fr.font.name = "Times New Roman"
fr.font.size = Pt(10)

abstract_path = OUT / "Standalone_Abstract_Working_Draft.docx"
doc.save(abstract_path)

pdf_path = OUT / "Standalone_Abstract_Working_Draft.pdf"
pdf_doc = SimpleDocTemplate(
    str(pdf_path), pagesize=A4,
    rightMargin=inch, leftMargin=inch, topMargin=inch, bottomMargin=0.9*inch,
    title="Standalone Abstract Working Draft",
    author="Researcher",
    subject="Evidence-bounded dissertation abstract working draft",
)
title_style = ParagraphStyle("Title", fontName="Times-Bold", fontSize=13, leading=17,
                             alignment=TA_CENTER, spaceAfter=12)
heading_style = ParagraphStyle("Heading", fontName="Times-Bold", fontSize=17, leading=21,
                               alignment=TA_LEFT, spaceBefore=8, spaceAfter=14)
body_style = ParagraphStyle("Body", fontName="Times-Roman", fontSize=11, leading=15.4,
                            alignment=TA_JUSTIFY, firstLineIndent=18, spaceAfter=10)
keywords_style = ParagraphStyle("Keywords", fontName="Times-Roman", fontSize=10.5, leading=14,
                                alignment=TA_LEFT)
story = [Paragraph(escape(title), title_style), Spacer(1, 6),
         Paragraph("Abstract", heading_style), Paragraph(escape(abstract), body_style),
         Paragraph("<b>Keywords:</b> " + escape(keywords), keywords_style)]
def draw_roman_page(canvas, document):
    canvas.saveState()
    canvas.setFont("Times-Roman", 10)
    canvas.drawCentredString(A4[0] / 2, 0.45 * inch, "ii")
    canvas.restoreState()
pdf_doc.build(story, onFirstPage=draw_roman_page)

prompt = f'''# Thesis completion prompt (evidence-preserving)

Use the following prompt only with the editable dissertation source when it is available:

> Review and edit my master's dissertation using the attached GISMA thesis template as a formatting and structure guide. The template PDF is a sample: do not copy its dummy title, sample author names, degree, supervisor, semester, or placeholder prose. Preserve my original files and create a separate working copy. Keep the six-chapter hierarchy and all verified figures, tables, references, appendices, and evidence. Put the abstract on its own page and also deliver a standalone abstract file.
>
> Make only corrections supported by the source manuscript or evidence files. Use terminology that describes the measured construct as a timing-based connection-risk proxy or candidate connection opportunity. The study has not observed actual passenger itineraries, boarding decisions, implemented interventions, prospective live outcomes, or realised passenger disruption reductions. Keep live operational validation marked not completed and passenger-impact reduction marked not evaluated. Historical replay and controlled-delay scenarios must remain labelled simulations/proxies.
>
> Reuse the already verified frozen Random Forest and its original 15 predictors. Do not retrain it or alter its threshold unless the evidence repository explicitly documents a justified change. Do not invent results, citations, approvals, supervisor confirmation, ethics approval, AI-use permission, declarations, names, or signatures. The source currently says research questions are proposed, ethics/AI status is unverified, full-text citation review is incomplete, and the bibliography still needs verification; flag these for the author rather than claiming they are resolved. Do not wait for a professor response to perform mechanical editing, but never state that an unverified approval exists.
>
> Correct the title and result labels to avoid implying observed passenger-level missed connections. Preserve the low additional-station precision (6.87%), selection limits, missing-feature limitations, and the holding-budget caveats for the 52.39%/48.45% historical replay results. Include the 17 December 2026 public GTFS-RT snapshot only as evidence of feed access and target-station presence: the snapshot had incomplete trip-ID joins (Hannover 61.8%, Hildesheim 90.0%, Göttingen 97.7%) and no verified platform mapping, so it did not produce live model validation.
>
> Keep all tables and figures intact. Fix cross-references, contents, page numbers, captions, and bibliography formatting after edits. Export a PDF and visually inspect every page for clipping, missing charts, broken tables, and incorrect page references. Deliver an editable DOCX and PDF plus a short correction log. Label the result a working draft wherever required author declarations, permissions, source checks, or approvals remain unresolved; do not call it submission-ready until those items are actually verified.

## Open items recorded in the supplied review

- Confirm the final research aim/questions against the approved proposal; the manuscript still calls them proposed.
- Complete accurate authorship and AI-use declarations using the actual applicable university requirements. Approval/permission is not verified in the reviewed materials.
- Verify all cited publications and ensure each supports its associated claim; the manuscript itself says full-text review is incomplete.
- Align the title and “missed passenger connection” wording with timing-proxy outcomes.
- Change the historical replay table’s “Reduction” label to a proxy-preservation label.
- Explain repository/evidence counts and access; no complete independent pipeline rerun was established.
- Keep live operational validation and actual passenger disruption reduction as future work requiring prospective/field evidence.

## Source limitation for this task

The authorized folders contain `Thesis_16.pdf` but no editable thesis DOCX. A template-aligned PDF working copy has been assembled and visually checked; its original chapter pages, charts and tables were retained. Without the editable source, body prose, bibliography and cross-references could not be fully edited at source level. The output is therefore a working draft, not a fully source-verified or submission-ready dissertation.
'''
prompt_path = OUT / "Thesis_Completion_Prompt_and_Open_Items.md"
prompt_path.write_text(prompt, encoding="utf-8")
print(abstract_path)
print(pdf_path)
print(prompt_path)
