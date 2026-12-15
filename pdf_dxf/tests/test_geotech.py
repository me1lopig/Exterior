import io
import fitz
import pytest

from geocad.geotech import INTERVAL_REGEX, extract_intervals,visual_group,normalize_text,parse_filename_sondeo
from geocad.validation import check_intervals
from geocad.geotech import LithoInterval


def make_example_pdf():
    d=fitz.open()
    p=d.new_page(width=1191.12,height=841.92)
    p.insert_text((140,198),"0,00 m. - 1,20 m. Arcillas ligeramente limosas.",fontsize=9)
    p.insert_text((140,240),"1,20 m. - 3,50 m. Margas grises.",fontsize=9)
    return d


def test_regex_spanish_decimals():
    ms=list(INTERVAL_REGEX.finditer("0,00 m. - 0,70 m. arcilla. 0.70 m - 1.20 m grava"))
    assert len(ms)==2
    assert ms[0].group(1)=="0,00"
    assert ms[1].group(2)=="1.20"


def test_realistic_pdf_extract():
    with make_example_pdf() as d:
        data, issues=extract_intervals(d)
    assert len(data)==2
    assert data[0].thickness_m==1.20
    assert data[1].visual_group=="marga"
    assert not issues
    assert not check_intervals(data)


def test_duplicate_on_page_transition():
    with make_example_pdf() as d:
        p=d.new_page(width=1191.12,height=841.92)
        p.insert_text((140,198),"1,20 m. - 3,50 m. Margas grises.",fontsize=9)
        res,_=extract_intervals(d)
    assert len(res)==2
    assert res[-1].source_pages==[1,2]


def test_continuity_issues():
    a=LithoInterval(0,1,"arcilla",[1])
    b=LithoInterval(1.2,2,"marga",[1])
    c=LithoInterval(1.8,3,"caliza",[2])
    issues=check_intervals([a,b,c])
    assert {i["code"] for i in issues}=={"HUECO","SOLAPE"}


def test_normalization_and_name():
    assert "plasticidad" in normalize_text("plasƟcidad")
    assert parse_filename_sondeo("Sondeo_CC-S05'_ejemplo.pdf")=="CC-S05'"


def test_regression_real_three_sondeos():
    """Regresion de los PDF de referencia; todos los intervalos se explicitan."""
    from pathlib import Path
    from zipfile import ZipFile
    from geocad.pipeline import load_pdfs
    data=Path(__file__).resolve().parents[1]/"ejemplos"/"sondeos.zip"
    if not data.exists():
        pytest.skip("PDF originales excluidos del repositorio publico por privacidad")
    pdfs=load_pdfs([("sondeos.zip",data.read_bytes())])
    observed={}
    for name,raw in pdfs:
        with fitz.open(stream=raw,filetype="pdf") as d:
            arr,issues=extract_intervals(d)
            assert not check_intervals(arr),name
            observed[parse_filename_sondeo(name)]=(len(arr),round(arr[-1].bottom_m,2))
    assert observed=={"CC-S04":(21,40.60),"CC-S05":(12,40.45),"CC-S05'":(11,40.75)}
