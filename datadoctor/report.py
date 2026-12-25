"""PDF export of aggregate results (no raw row samples)."""
import io,html
from reportlab.lib import colors
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.platypus import SimpleDocTemplate,Paragraph,Spacer,Table,TableStyle
from reportlab.lib.enums import TA_LEFT

def pdf_report(s):
    f=io.BytesIO(); styles=getSampleStyleSheet(); styles["Normal"].fontSize=9; styles["Normal"].leading=13
    story=[]
    def P(t,style="Normal"): return Paragraph(html.escape(str(t)),styles[style])
    def h(t): story.extend([Spacer(1,10),P(t,"Heading2")])
    def table(head,rows,widths):
        data=[[P(x) for x in head]]+[[P(x) for x in r] for r in rows]
        t=Table(data,colWidths=widths,repeatRows=1,hAlign="LEFT")
        t.setStyle(TableStyle([("BACKGROUND",(0,0),(-1,0),colors.HexColor("#dbeafe")),("VALIGN",(0,0),(-1,-1),"TOP"),("ROWBACKGROUNDS",(0,1),(-1,-1),[colors.white,colors.HexColor("#f3f6f9")]),("BOTTOMPADDING",(0,0),(-1,-1),6),("TOPPADDING",(0,0),(-1,-1),6)]))
        story.append(t)
    q=s["quality"]
    story.extend([P("DataDoctor | Diagnostic report","Title"),P(f"Dataset: {s['dataset']} | Reference: {s['reference'] or 'None'}"),P(f"Scan: {s['created_at']} | Rows: {s['rows']:,} | Columns: {s['cols']}"),Spacer(1,12),P(f"Data health: {q['score']:.2f}/100  |  Scoring coverage: {q['coverage']}%","Heading2"),P("Weighted score is a project-defined summary, not proof that data is accurate. Unmeasured dimensions are excluded.")])
    table(["Dimension","Score","Weight"],[[x["name"],"Not measured" if x["score"] is None else x["score"],x["weight"]] for x in q["dimensions"]],[2.7*inch,1.6*inch,1.2*inch])
    h("Quality findings")
    table(["Column","Severity","Count","Finding"],[[x["column"],x["severity"],x["count"] if x["count"] is not None else "N/A",x["message"]] for x in q["issues"]] or [["—","—","—","No flagged issues"]],[1.25*inch,.7*inch,.6*inch,2.95*inch])
    h("Drift & anomalies")
    story.append(P(s["drift"]["note"]))
    if s["drift"]["features"]:
        table(["Feature","Test","Effect","Adjusted q","Flag"],[[x["column"],x["test"],f"{x['effect']:.3f}",f"{x['q']:.3g}","Drift" if x["drift"] else "Stable"] for x in s["drift"]["features"]],[1.55*inch,1.1*inch,.9*inch,.95*inch,1*inch])
    story.append(P(s["anomalies"]["note"]))
    for x in s["anomalies"]["methods"]: story.append(P(f"{x['name']}: {x['count']} potential anomalies"))
    h("Diagnostic hypotheses")
    for x in s["diagnoses"]: story.append(P(f"{x['hypothesis']}: {x['evidence']}. {x['status']}"))
    if not s["diagnoses"]:story.append(P("No hypotheses generated."))
    h("Recommended actions")
    for x in s["suggestions"]: story.append(P(x["description"]))
    story.append(P("Review findings and obtain approval before applying repair actions. Drift alone is not evidence of a performance decline."))
    SimpleDocTemplate(f,pagesize=(612,792),rightMargin=60,leftMargin=60,topMargin=48,bottomMargin=48,title="DataDoctor diagnostic report").build(story)
    return f.getvalue()
