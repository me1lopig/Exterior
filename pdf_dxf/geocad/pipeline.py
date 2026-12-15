"""Pipeline integral y aislado para archivos PDF y ZIP de registros de sondeos."""
from __future__ import annotations
import csv
import hashlib
import io
import json
from pathlib import Path
import tempfile
import zipfile

import ezdxf
import fitz

from . import __version__
from .geotech import extract_intervals,parse_filename_sondeo,VERSION
from .validation import check_intervals,pdf_diagnostics,check_graphics,summary_counts
from .semantic import write_semantic_dxf
from .reporting import validation_pdf
from .graphics import convert_pdf, safe_name

MAX_PDFS=40
MAX_EACH_PDF=20*1024*1024
MAX_TOTAL=100*1024*1024
CSV_COLUMNS=["sondeo","archivo_origen","inicio_m","fin_m","espesor_m","grupo_visual",
             "descripcion_literal","paginas_origen","bbox_pdf_puntos","metodo"]


def _pdf_check(data: bytes, name: str):
    if not data.lstrip()[:1024].startswith(b"%PDF-"):
        raise ValueError(f"{name}: no presenta una cabecera PDF valida")
    try:
        d=fitz.open(stream=data,filetype="pdf")
        if d.needs_pass or d.is_encrypted:
            raise ValueError(f"{name}: PDF cifrado no admitido")
        if len(d)>150:
            raise ValueError(f"{name}: mas de 150 paginas no admitidas")
        d.close()
    except Exception as e:
        raise ValueError(f"{name}: PDF no legible ({e})") from e


def load_pdfs(uploaded: list[tuple[str,bytes]]) -> list[tuple[str,bytes]]:
    """Acepta PDF/ZIP; valida contenido, tamano y razon de expansion de ZIP."""
    pdfs=[]
    total=0
    for name,content in uploaded:
        lower=name.lower()
        if lower.endswith(".pdf"):
            members=[(Path(name).name,content)]
        elif lower.endswith(".zip"):
            members=[]
            with zipfile.ZipFile(io.BytesIO(content)) as z:
                entries=[x for x in z.infolist() if not x.is_dir() and x.filename.lower().endswith(".pdf")]
                if len(entries)>MAX_PDFS:
                    raise ValueError(f"{name}: ZIP excede {MAX_PDFS} PDF")
                for entry in entries:
                    if entry.flag_bits & 1:
                        raise ValueError(f"{name}: no se admiten ZIP cifrados")
                    if entry.file_size>MAX_EACH_PDF:
                        raise ValueError(f"{name}: el PDF interno excede 20 MB")
                    if entry.file_size>0 and entry.file_size/max(1,entry.compress_size)>200:
                        raise ValueError(f"{name}: ratio de compresion anomala")
                    members.append((Path(entry.filename).name,z.read(entry)))
        else:
            raise ValueError(f"Formato no admitido: {name}")
        for fn,data in members:
            if len(data)>MAX_EACH_PDF:
                raise ValueError(f"{fn}: supera el limite de 20 MB")
            total+=len(data)
            if total>MAX_TOTAL or len(pdfs)>=MAX_PDFS:
                raise ValueError("Limite de lote: 40 PDF o 100 MB de datos descomprimidos")
            _pdf_check(data,fn)
            pdfs.append((fn,data))
    if not pdfs:
        raise ValueError("No se han encontrado PDF validos")
    return pdfs


def _interval_rows(name,borehole,intervals):
    return [{"sondeo":borehole,"archivo_origen":name,"inicio_m":it.top_m,"fin_m":it.bottom_m,
             "espesor_m":it.thickness_m,"grupo_visual":it.visual_group,
             "descripcion_literal":it.description,"paginas_origen":",".join(map(str,it.source_pages)),
             "bbox_pdf_puntos":json.dumps(it.pdf_bbox,ensure_ascii=False),
             "metodo":it.extraction_method} for it in intervals]


def csv_bytes(rows: list[dict]) -> bytes:
    handle=io.StringIO(newline="")
    writer=csv.DictWriter(handle,fieldnames=CSV_COLUMNS,delimiter=";",extrasaction="ignore")
    writer.writeheader()
    writer.writerows(rows)
    return handle.getvalue().encode("utf-8-sig")


def process_batch(uploaded: list[tuple[str,bytes]], *, scale_mm_m: float=5.0,
                  bbox_fraction: tuple[float,float,float,float]=(0.105,0.20,0.39,0.91),
                  tolerance_m:float=0.02, graphic:bool=True,
                  semantic:bool=True) -> dict:
    if not (graphic or semantic):
        raise ValueError("Debe habilitarse al menos una salida CAD")
    pdfs=load_pdfs(uploaded)
    results=[]
    rows_all=[]
    with tempfile.TemporaryDirectory(prefix="sondeoscad_v2_") as td:
        out=Path(td)/"resultado"
        out.mkdir()
        used_names=set()
        for source,raw in pdfs:
            src_sha=hashlib.sha256(raw).hexdigest()
            basename=safe_name(Path(source).stem)[:65] or "Sondeo"
            stem=f"{basename}_{src_sha[:7]}"
            if stem in used_names:
                raise ValueError(f"Archivo repetido: {source}")
            used_names.add(stem)
            folder=out/stem
            folder.mkdir()
            with fitz.open(stream=raw,filetype="pdf") as doc:
                borehole=parse_filename_sondeo(source)
                intervals, initial_issues=extract_intervals(doc,bbox_fraction)
                diagnostics=pdf_diagnostics(doc)
                issues=initial_issues+check_intervals(intervals,tolerance_m)+check_graphics(diagnostics)
                pages=len(doc)
            (folder/"imagenes").mkdir(exist_ok=True)
            (folder/"hojas").mkdir(exist_ok=True)
            source_pdf=Path(td)/f"{stem}.pdf"
            source_pdf.write_bytes(raw)
            graphic_err=None
            if graphic:
                pdf_dxf=convert_pdf(source_pdf,folder,{})
                try:
                    dxf=ezdxf.readfile(pdf_dxf)
                    graphic_err=len(dxf.audit().errors)
                except Exception as e:
                    graphic_err=-1
                    issues.append({"severity":"ERROR","code":"DXF_GRAFICO_INVALIDO","page":None,
                                   "message":f"Error abriendo DXF generado: {e}"})
                if graphic_err and graphic_err>0:
                    issues.append({"severity":"ERROR","code":"DXF_GRAFICO_AUDIT","page":None,
                                   "message":f"La auditoria DXF informa {graphic_err} errores"})
            semantic_info=None
            if semantic and intervals:
                semantic_info=write_semantic_dxf(folder/f"{stem}_geotecnico.dxf",borehole,intervals,scale_mm_m)
                if semantic_info["audit_errors"]:
                    issues.append({"severity":"ERROR","code":"DXF_GEOTECNICO_AUDIT","page":None,
                                   "message":f"La auditoria del DXF geotecnico informa {semantic_info['audit_errors']} errores"})
            row=_interval_rows(source,borehole,intervals)
            rows_all.extend(row)
            (folder/"intervalos.csv").write_bytes(csv_bytes(row))
            result={"source_name":source,"sha256":src_sha,"borehole":borehole,"pages":pages,
                    "extractor_version":VERSION,"interval_count":len(intervals),
                    "min_depth_m":min((a.top_m for a in intervals),default=0.0),
                    "max_depth_m":max((a.bottom_m for a in intervals),default=0.0),
                    "counts":summary_counts(issues),"issues":issues,
                    "intervals":[it.as_dict() for it in intervals],
                    "page_diagnostics":diagnostics,
                    "graphic_dxf_audit_errors":graphic_err,
                    "semantic_dxf_audit_errors":None if semantic_info is None else semantic_info["audit_errors"],
                    "relative_folder":stem}
            (folder/"validacion.json").write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding="utf-8")
            validation_pdf(folder/"informe_validacion.pdf",result)
            results.append(result)
        config={"app_version":__version__,"output_format":"DXF",
                "graphics":graphic,"geotechnical":semantic,"scale_mm_m":scale_mm_m,
                "lithology_bbox_fraction":bbox_fraction,"tolerance_m":tolerance_m,
                "qc_level":"automatico; pendiente contraste con PDF por profesional"}
        (out/"configuracion.json").write_text(json.dumps(config,indent=2,ensure_ascii=False),encoding="utf-8")
        (out/"intervalos_todos.csv").write_bytes(csv_bytes(rows_all))
        (out/"resumen_validacion.json").write_text(json.dumps(results,ensure_ascii=False,indent=2),encoding="utf-8")
        bio=io.BytesIO()
        with zipfile.ZipFile(bio,"w",compression=zipfile.ZIP_DEFLATED,compresslevel=6) as zz:
            for file in sorted(out.rglob("*")):
                if file.is_file():
                    zz.write(file,file.relative_to(out).as_posix())
        return {"zip_bytes":bio.getvalue(),"reports":results,"rows":rows_all,
                "intervalos_csv":csv_bytes(rows_all),"config":config}
