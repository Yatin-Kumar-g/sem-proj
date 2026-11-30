from html import escape
from io import BytesIO

from reportlab.lib import colors
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import KeepTogether, Paragraph, SimpleDocTemplate, Spacer


def generate(project, scan, decisions):
    data = BytesIO()
    styles = getSampleStyleSheet()
    styles["Title"].textColor = colors.HexColor("#173D36")
    doc = SimpleDocTemplate(
        data, title=f"NeuralForge | {project.name}", author="NeuralForge"
    )

    def p(text, style="BodyText"):
        return Paragraph(escape(str(text)), styles[style])

    result = scan.result
    findings = result["findings"]
    body = [
        p("NeuralForge", "Title"),
        p("Source review report", "Heading1"),
        p(project.name, "Heading2"),
        p(f"Scan {scan.id} | {scan.label} | {scan.created}"),
        p(
            f"{len(scan.files)} files reviewed | {len(findings)} findings and model candidates"
        ),
    ]
    if "delta" in result:
        d = result["delta"]
        body.append(
            p(
                f"Since scan {scan.parent}: {d['added']} added, {d['cleared']} cleared, {d['persistent']} persistent."
            )
        )
    body.extend(
        [
            p("Coverage", "Heading2"),
            p(", ".join(f"{e}: {s}" for e, s in result["engines"].items())),
        ]
    )
    body.extend(p(w) for w in result["warnings"])
    ev = result["evaluation"]
    body.extend(
        [
            p("Model evidence", "Heading2"),
            p(
                f"{result['model']} | {ev['train']} training snippets | {ev['holdout']} synthetic holdout snippets | F1 {ev['f1']}. Scores measure similarity to curated review examples. Independent validation is required for use beyond this demo."
            ),
        ]
    )
    for f in findings:
        body.append(
            KeepTogether(
                [
                    p(f"{f['id']}. {f['title']}", "Heading3"),
                    p(
                        f"{f['severity']} | {f['rule']} | {f['cwe']} | {f['path']}:{f['line']}"
                    ),
                    p(f["reason"]),
                    p(f["fix"]),
                    p(
                        f"Evidence: {', '.join(f['engines'])} | ML review score {f['score']:.1%} | Decision: {decisions.get(f['id'], 'open')}"
                    ),
                    Spacer(1, 5),
                ]
            )
        )
    if not findings:
        body.append(
            p("No findings in the enabled checks. Review scan coverage and warnings.")
        )

    def footer(canvas, _):
        canvas.setFont("Helvetica", 9)
        canvas.drawRightString(doc.pagesize[0] - 60, 35, f"NeuralForge  /  {doc.page}")

    doc.build(body, onFirstPage=footer, onLaterPages=footer)
    return data.getvalue()
