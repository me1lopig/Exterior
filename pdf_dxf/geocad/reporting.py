"""Informes tecnicos de comprobacion de conversion automatica."""
from __future__ import annotations
from pathlib import Path
from html import escape

from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, KeepTogether


def validation_pdf(output_path: Path, result: dict) -> None:
    styles=getSampleStyleSheet()
    styles.add(ParagraphStyle(name="TitleG",parent=styles["Title"],fontSize=17,leading=20,
                              textColor=colors.HexColor("#183648"),spaceAfter=9))
    styles.add(ParagraphStyle(name="HeadG",parent=styles["Heading2"],fontSize=10.5,
                              textColor=colors.HexColor("#1F6075"),spaceBefore=9,spaceAfter=4))
    styles.add(ParagraphStyle(name="BodyG",parent=styles["BodyText"],fontSize=8.3,leading=11.4,
                              spaceAfter=4,alignment=TA_LEFT))
    styles.add(ParagraphStyle(name="TinyG",parent=styles["BodyText"],fontSize=7.1,leading=9.5))
    def p(t,st="BodyG"):
        return Paragraph(escape(str(t)).replace("\n","<br/>"),styles[st])
    story=[p("INFORME DE VALIDACION - SONDEOSCAD V2","TitleG"),
           p("Revision automatica preliminar | NO constituye certificacion, control topografico ni aprobacion geotecnica."),
           p("Documento de origen","HeadG"),p(result["source_name"]),
           p("Sondeo: "+result["borehole"]),
           p("SHA256 fuente: "+result["sha256"]),
           p("Version extractor: "+result["extractor_version"]),
           p("Controles automaticos","HeadG")]
    n=result["counts"]
    info=[("Paginas",str(result["pages"])),
          ("Intervalos unicos",str(result["interval_count"])),
          ("Rango cubierto (m)",f"{result['min_depth_m']:.2f} - {result['max_depth_m']:.2f}" if result["interval_count"] else "Sin datos"),
          ("Incidencias",f"{n['ERROR']} errores / {n['AVISO']} avisos / {n['INFO']} informativas"),
          ("DXF grafico - auditoria",str(result.get("graphic_dxf_audit_errors","No comprobado"))),
          ("DXF geotecnico - auditoria",str(result.get("semantic_dxf_audit_errors","No generado")))]
    t=Table([[p(a,"TinyG"),p(b,"TinyG")] for a,b in info],colWidths=[65*mm,110*mm],hAlign="LEFT")
    t.setStyle(TableStyle([("BACKGROUND",(0,0),(-1,-1),colors.HexColor("#F3F6F7")),
                           ("BOX",(0,0),(-1,-1),0.3,colors.HexColor("#DCE4E7")),
                           ("VALIGN",(0,0),(-1,-1),"TOP"),
                           ("BOTTOMPADDING",(0,0),(-1,-1),5),
                           ("TOPPADDING",(0,0),(-1,-1),5)]))
    story.append(t)
    story.append(p("Incidencias y trazabilidad","HeadG"))
    if not result["issues"]:
        story.append(p("No se detectaron incidencias mediante los controles automaticos implementados."))
    else:
        for it in result["issues"][:100]:
            pg=" - pagina "+str(it["page"]) if it.get("page") else ""
            story.append(p(f"[{it['severity']}] {it['code']}{pg}: {it['message']}","TinyG"))
        if len(result["issues"])>100:
            story.append(p(f"Se omiten {len(result['issues'])-100} incidencias; consultar JSON.","TinyG"))
    story.append(p("Diagnostico por pagina","HeadG"))
    rows=[[p("Pagina","TinyG"),p("Texto","TinyG"),p("Vectores","TinyG"),
           p("Curvas no reconstruidas","TinyG"),p("Imagenes","TinyG")]]
    for page in result["page_diagnostics"]:
        rows.append([p(page["page"],"TinyG"),p(page["text_characters"],"TinyG"),
                     p(page["vector_paths"],"TinyG"),p(page["curve_segments"],"TinyG"),
                     p(page["images"],"TinyG")])
    table=Table(rows,colWidths=[25*mm,30*mm,35*mm,53*mm,30*mm],repeatRows=1,hAlign="LEFT")
    table.setStyle(TableStyle([("BACKGROUND",(0,0),(-1,0),colors.HexColor("#D9E9EE")),
                               ("GRID",(0,0),(-1,-1),0.25,colors.HexColor("#C2CED2")),
                               ("VALIGN",(0,0),(-1,-1),"MIDDLE"),
                               ("TOPPADDING",(0,0),(-1,-1),4),
                               ("BOTTOMPADDING",(0,0),(-1,-1),4)]))
    story.extend([table,p("Alcance y limitaciones","HeadG"),
                  p("Extraccion por expresiones regulares y posicion de bloques. Solo se reconocen intervalos litologicos que contienen dos profundidades expresas en metros; no se interpretan automaticamente SPT, RQD, nivel freatico ni coordenadas UTM."),
                  p("Los colores y familias de la columna DXF son etiquetas visuales heuristicas sin caracterizacion geotecnica normativa. Los intervalos se representan a escala vertical indicada; el dibujo no esta georreferenciado."),
                  p("La auditoria DXF comprueba consistencia interna del archivo, no fidelidad pixel a pixel ni apertura en una version concreta de AutoCAD/BricsCAD. Imagenes externas deben mantenerse junto a DXF."),
                  p("Revision humana obligatoria frente al PDF fuente antes de usar los datos en decisiones de proyecto.")])
    def footer(canvas,doc):
        canvas.saveState()
        canvas.setFont("Helvetica",7)
        canvas.setFillColor(colors.HexColor("#607985"))
        canvas.drawString(17*mm,13*mm,"SondeosCAD v2 - Informe generado automaticamente")
        canvas.drawRightString(195*mm,13*mm,f"Pagina {doc.page}")
        canvas.restoreState()
    output_path.parent.mkdir(parents=True,exist_ok=True)
    document=SimpleDocTemplate(str(output_path),pagesize=A4, leftMargin=17*mm,rightMargin=17*mm,
                               topMargin=16*mm,bottomMargin=22*mm,title="Validacion SondeosCAD v2")
    document.build(story,onFirstPage=footer,onLaterPages=footer)
