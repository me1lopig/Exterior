"""Capturas reales de GeoPerfil con campaña sintética incluida. No modifica la app."""
from pathlib import Path
import os, json, time, subprocess, sys
from urllib.request import urlopen
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[2]
APP = ROOT / "geoperfil"
OUT = APP / "capturas_manual"
OUT.mkdir(exist_ok=True)
URL = "http://127.0.0.1:8501"
LOG = OUT / "streamlit.log"
records = []

def wait_server():
    for _ in range(90):
        try:
            if urlopen(URL+"/_stcore/health",timeout=2).status == 200:
                return
        except Exception:
            time.sleep(1)
    raise RuntimeError("Streamlit no responde")

def run():
    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=True, args=["--no-sandbox"])
        page = browser.new_page(viewport={"width":1600,"height":1080},device_scale_factor=1.5)
        page.set_default_timeout(45000)
        page.on("pageerror", lambda e: records.append({"js_error":str(e)}))
        def shot(name, target=None):
            if target is not None:
                target.scroll_into_view_if_needed()
            page.wait_for_timeout(900)
            errors = page.locator('[data-testid="stException"]')
            if errors.count():
                raise RuntimeError(errors.first.inner_text())
            filename=name+".png"
            page.screenshot(path=str(OUT/filename),animations="disabled")
            records.append({"file":filename,"source":"Aplicación Streamlit original, campaña sintética del repositorio"})
        def nav(name, heading):
            page.locator('[data-testid="stRadio"]').filter(has_text="Datos").first.get_by_text(name,exact=True).click()
            page.get_by_role("heading",name=heading,exact=True).wait_for()
            page.evaluate("window.scrollTo(0,0)")
        def expand(label):
            item=page.locator("summary").filter(has_text=label).first
            item.scroll_into_view_if_needed()
            if item.evaluate("(e)=>!e.parentElement.open"):
                item.click()
            return item
        page.goto(URL,wait_until="domcontentloaded")
        page.get_by_role("heading",name="Datos de campaña").wait_for()
        shot("01_inicio")
        shot("02_datos_proyecto",expand("Datos generales del proyecto y escalas"))
        expand("Datos generales del proyecto y escalas").click()
        files=sorted(p for p in (APP/"ejemplos/campana_multifichero_sintetica").iterdir() if p.suffix.lower()==".xlsx")
        assert len(files)==5, files
        page.locator('input[type="file"]').last.set_input_files([str(p) for p in files])
        page.get_by_text("Archivos conservados (5)",exact=True).wait_for()
        shot("03_carga",page.get_by_text("Archivos conservados (5)",exact=True))
        shot("04_editor",expand("Visualizar y corregir archivos"))
        expand("Visualizar y corregir archivos").click()
        page.get_by_role("button",name="Validar archivos",exact=True).click()
        page.get_by_text("Campaña validada. Revise las incidencias antes de aplicar.",exact=True).wait_for()
        shot("05_validacion",page.get_by_text("Campaña validada. Revise las incidencias antes de aplicar."))
        shot("06_estaciones",expand("Comprobar estaciones (PK y cotas)"))
        if page.locator("summary").filter(has_text="Comprobar SPT").count():
            shot("07_spt",expand("Comprobar SPT"))
        confirm=page.get_by_text("Confirmo la sustitucion de datos y el descarte de la interpretacion actual",exact=True)
        confirm.click()
        page.get_by_role("button",name="Aplicar campana validada",exact=True).click()
        page.get_by_text("Datos de campana validados.",exact=True).wait_for()
        nav("Trazado","Eje y proyeccion")
        shot("08_trazado",page.get_by_role("heading",name="Eje y proyeccion"))
        shot("09_extension",page.get_by_role("heading",name="Extension del perfil"))
        for label in ["Nivel freático y geometría de proyecto","Nivel freatico y geometria de proyecto"]:
            if page.locator("summary").filter(has_text=label).count():
                shot("10_elementos",expand(label))
                break
        nav("Unidades","Unidades geológicas")
        shot("11_unidades",page.get_by_role("heading",name="Unidades geológicas"))
        nav("Interpretación","MiniCAD de interpretacion")
        # La interfaz es un iframe Streamlit real, no un dibujo recreado.
        frame=page.frame_locator('iframe[title*="minicad"]').first
        try:
            frame.locator("#cad").wait_for(timeout=15000)
        except Exception:
            frame=page.frame_locator("iframe").last
            frame.locator("#cad").wait_for()
        shot("12_minicad",page.locator("iframe").last)
        frame.locator("#cad").screenshot(path=str(OUT/"13_minicad_perfil.png"))
        records.append({"file":"13_minicad_perfil.png","source":"SVG real del componente MiniCAD"})
        frame.locator("#drawBtn").click()
        shot("14_minicad_contacto",page.locator("iframe").last)
        shot("15_hipotesis",expand("Hipotesis y comparacion"))
        nav("Perfil","Perfil integrado")
        shot("16_perfil",page.get_by_role("heading",name="Perfil integrado"))
        plot=page.locator('[data-testid="stPlotlyChart"]').first
        plot.wait_for()
        shot("17_perfil_grafico",plot)
        nav("Exportar","Exportacion y trazabilidad")
        shot("18_exportar",page.get_by_role("heading",name="Exportacion y trazabilidad"))
        shot("19_documentacion",page.locator("summary").filter(has_text="Configuración de documentación").first)
        shot("20_revisiones",expand("Historial de revisiones"))
        for text,filename in [("Plano PDF","21_pdf"),("Generar paquete de hojas","22_hojas"),("Descargar validación DXF","23_control_dxf"),("Descargar control de integridad","24_integridad")]:
            loc=page.get_by_role("button",name=text,exact=False)
            if loc.count():
                shot(filename,loc.first)
        browser.close()

if __name__ == "__main__":
    with LOG.open("w",encoding="utf-8") as log:
        proc=subprocess.Popen([sys.executable,"-m","streamlit","run",str(APP/"app.py"),"--server.headless=true","--server.port=8501","--browser.gatherUsageStats=false"],cwd=APP,stdout=log,stderr=subprocess.STDOUT)
        try:
            wait_server()
            run()
        finally:
            (OUT/"manifest.json").write_text(json.dumps(records,ensure_ascii=False,indent=2),encoding="utf-8")
            proc.terminate()
            try: proc.wait(timeout=10)
            except subprocess.TimeoutExpired: proc.kill()
