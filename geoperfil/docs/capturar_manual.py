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

def make_demo():
    """Datos inventados exclusivamente para el manual."""
    import openpyxl
    target=OUT/"campana_sintetica"
    target.mkdir(exist_ok=True)
    def write(name, headers, rows):
        wb=openpyxl.Workbook()
        ws=wb.active
        ws.title="Datos"
        ws.append(headers)
        for row in rows: ws.append(row)
        wb.save(target/name)
    write("PERFIL1.xlsx",["Estación","Distancia","Cota"],[
        ["STA",0,120],["S-01",5,121],["P-01",12,120.4],
        ["S-02",20,119.7],["P-02",26,118.9],["STA",30,118.4]])
    write("BKFL.xlsx",["Descripción Muestra","Profundidad inicial","Profundidad final","Estrato","Descripción"],[
        ["S-01",0,2.5,1,"Relleno antrópico"],["S-01",2.5,7,2,"Arena limosa"],["S-01",7,12,3,"Arcilla"],
        ["S-02",0,3,1,"Relleno antrópico"],["S-02",3,6.5,2,"Arena limosa"],["S-02",6.5,12,3,"Arcilla"]])
    rows=[]
    for j,key in enumerate(["P-01","P-02"]):
        for i in range(1,41):
            n=(3+i%4+j) if i<=12 else ((10+i%5+j) if i<=30 else (18+i%7+j))
            rows.append([key,round(i*.2,2),n,"2026-01-15"])
    write("DPRG.xlsx",["Descripción Muestra","Profundidad","Número de Golpes","Fecha Entrada"],rows)
    write("ISPT.xlsx",["Descripción Muestra","Profundidad inicial"]+
          [f"ISPT_INC{i}" for i in range(1,5)]+[f"ISPT_PEN{i}" for i in range(1,5)]+["SPT (valores centrales)"],[
        ["S-01",3,4,6,8,9,150,150,150,150,14],
        ["S-01",8,10,12,17,20,150,150,150,150,29],
        ["S-02",4,5,7,9,10,150,150,150,150,16],
        ["S-02",9,13,16,19,21,150,150,150,150,35]])
    write("ListadoLab.xlsx",["Unidad geotécnica","Descripción Muestra","Ensayo geotecnia","Profundidad inicial","Clasificación USCS","Tamiz Finos","LL","LP","IP","Humedad","RCS (kpa)"],[
        ["UG-02","S-01","MI",5,"SM",24,None,None,None,12,None],
        ["UG-03","S-01","MI",9,"CL",78,37,19,18,23,125],
        ["UG-03","S-02","MI",8,"CL",82,39,20,19,24,138]])
    return sorted(target.glob("*.xlsx"))

def run():
    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=True, args=["--no-sandbox"])
        page = browser.new_page(viewport={"width":1600,"height":1320},device_scale_factor=1.5)
        page.set_default_timeout(45000)
        page.add_init_script("""window.addEventListener('message',e=>{if(e.data?.type==='streamlit:render'&&e.data.args?.model)window.__gp_model=e.data.args.model;});""")
        page.on("pageerror", lambda e: records.append({"js_error":str(e)}))
        def stable():
            # Espera al final de las reruns de Streamlit: no fotografiar widgets
            # atenuados (data-stale) ni la interfaz mientras se calcula.
            page.wait_for_function("""() => {
                const visible = el => !!(el.getClientRects().length &&
                  getComputedStyle(el).visibility !== 'hidden');
                const running = [...document.querySelectorAll('button')].some(el =>
                   visible(el) && (el.innerText.trim() === 'Stop' ||
                   el.getAttribute('aria-label') === 'Stop' ||
                   el.getAttribute('title') === 'Stop'));
                const stale = [...document.querySelectorAll('[data-stale="true"]')].some(visible);
                return !running && !stale;
            }""", timeout=90000)
            page.wait_for_timeout(650)
        def panel(label):
            item=expand(label)
            return item.locator("xpath=..")
        def shot(name, target=None, detail=False):
            if target is not None:
                target.evaluate("e=>e.scrollIntoView({block:'center',inline:'nearest'})")
            stable()
            errors = page.locator('[data-testid="stException"]')
            if errors.count():
                raise RuntimeError(errors.first.inner_text())
            filename=name+".png"
            if detail and target is not None:
                target.screenshot(path=str(OUT/filename),animations="disabled",timeout=60000)
            else:
                page.screenshot(path=str(OUT/filename),animations="disabled")
            records.append({"file":filename,"source":"Aplicación Streamlit original, campaña sintética didáctica creada por capturar_manual.py"})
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
        shot("02_datos_proyecto",panel("Datos generales del proyecto y escalas"),detail=True)
        expand("Datos generales del proyecto y escalas").click()
        files=make_demo()
        assert len(files)==5, files
        page.locator('input[type="file"]').last.set_input_files([str(p) for p in files])
        page.get_by_text("Archivos conservados (5)",exact=True).wait_for()
        shot("03_carga",page.get_by_text("Archivos conservados (5)",exact=True))
        shot("04_editor",panel("Visualizar y corregir archivos"),detail=True)
        expand("Visualizar y corregir archivos").click()
        page.get_by_role("button",name="Validar archivos",exact=True).click()
        page.get_by_text("Campaña validada. Revise las incidencias antes de aplicar.",exact=True).wait_for()
        shot("05_validacion",page.get_by_text("Campaña validada. Revise las incidencias antes de aplicar."))
        shot("06_estaciones",panel("Comprobar estaciones (PK y cotas)"),detail=True)
        if page.locator("summary").filter(has_text="Comprobar SPT").count():
            shot("07_spt",panel("Comprobar SPT"),detail=True)
        confirm=page.get_by_text("Confirmo la sustitucion de datos y el descarte de la interpretacion actual",exact=True)
        confirm.click()
        page.get_by_role("button",name="Aplicar campana validada",exact=True).click()
        page.get_by_text("Datos de campana validados.",exact=True).wait_for()
        nav("Trazado","Eje y proyeccion")
        shot("08_trazado",page.get_by_role("heading",name="Eje y proyeccion"))
        shot("09_extension",page.get_by_role("heading",name="Extension del perfil"))
        for label in ["Nivel freático y geometría de proyecto","Nivel freatico y geometria de proyecto"]:
            if page.locator("summary").filter(has_text=label).count():
                shot("10_elementos",panel(label),detail=True)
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
        shot("12_minicad",page.locator("iframe").last,detail=True)
        frame.locator("#cad").screenshot(path=str(OUT/"13_minicad_perfil.png"))
        records.append({"file":"13_minicad_perfil.png","source":"SVG real del componente MiniCAD"})
        def actual_model():
            return frame.locator("#cad").evaluate("e=>window.__gp_model")
        def point(s,z):
            svg=frame.locator("#cad")
            pos=svg.evaluate("""(e,p)=>{
                const m=window.__gp_model.bounds,v=e.viewBox.baseVal;
                const pt=e.createSVGPoint();
                pt.x=58+(p.s-m.xmin)/(m.xmax-m.xmin)*(v.width-58-22);
                pt.y=24+(m.ymax-p.z)/(m.ymax-m.ymin)*(v.height-24-46);
                const q=pt.matrixTransform(e.getScreenCTM()),r=e.getBoundingClientRect();
                return {x:q.x-r.x,y:q.y-r.y};
            }""",{"s":s,"z":z})
            svg.click(position=pos,force=True)
        def wait_saved():
            page.wait_for_timeout(1600)
        try:
            frame.locator("#drawBtn").click()
            for s,z in [(0,117),(5,118.5),(20,116.7),(30,115.5)]: point(s,z)
            shot("14_minicad_contacto",page.locator("iframe").last,detail=True)
            frame.locator("#finishBtn").click()
            wait_saved()
            frame.locator("#drawBtn").click()
            for s,z in [(0,112.6),(5,114),(20,113.2),(30,111.7)]: point(s,z)
            frame.locator("#finishBtn").click()
            wait_saved()
            model=actual_model()
            zones=sorted(model.get("zonas",[]),key=lambda q:q["centro_z_m"],reverse=True)
            assert len(zones)>=3, "Los contactos no han cerrado tres zonas"
            for j,zone in enumerate(zones[:3]):
                frame.locator("#unitSelect").select_option(model["unidades"][j]["unidad_id"])
                frame.locator("#paintBtn").click()
                point(zone["centro_s_m"],zone["centro_z_m"])
                wait_saved()
            frame.locator("#selectBtn").click()
            shot("25_zonas_clasificadas",page.locator("iframe").last,detail=True)
            frame.locator("#cad").screenshot(path=str(OUT/"26_perfil_interpretado.png"))
            records.append({"file":"26_perfil_interpretado.png","source":"SVG real del componente MiniCAD"})
        except Exception as e:
            records.append({"warning":"Interpretación automatizada incompleta: "+str(e)[:400]})
            frame.locator("#selectBtn").click()
        shot("15_hipotesis",panel("Hipotesis y comparacion"),detail=True)
        nav("Perfil","Perfil integrado")
        shot("16_perfil",page.get_by_role("heading",name="Perfil integrado"))
        plot=page.locator('[data-testid="stPlotlyChart"]').first
        plot.wait_for()
        shot("17_perfil_grafico",plot,detail=True)
        try:
            page.get_by_role("button",name="Vista litológica",exact=True).click(timeout=5000)
            stable()
            shot("29_vista_litologica",page.locator('[data-testid="stPlotlyChart"]').first,detail=True)
            page.get_by_text("Laboratorio",exact=True).first.click(timeout=5000)
            stable()
            shot("30_laboratorio",page.locator('[data-testid="stPlotlyChart"]').first,detail=True)
        except Exception as e:
            records.append({"warning":"Vista litológica/laboratorio: "+str(e)[:300]})
        nav("Exportar","Exportacion y trazabilidad")
        shot("18_exportar",page.get_by_role("heading",name="Exportacion y trazabilidad"))
        shot("19_documentacion",panel("Configuración de documentación"),detail=True)
        shot("20_revisiones",panel("Historial de revisiones"),detail=True)
        def optional(label,fn):
            try: fn()
            except Exception as e: records.append({"warning":label+": "+str(e)[:300]})
        def capture_pdf():
            page.get_by_text("Generar también PDF vectorial",exact=True).click()
            loc=page.get_by_role("button",name="Plano PDF",exact=True)
            loc.wait_for(timeout=20000)
            shot("21_pdf",loc)
            with page.expect_download() as dl: loc.click()
            dl.value.save_as(OUT/"plano_ejemplo.pdf")
        def capture_hojas():
            expand("Paquete de planos por hojas a escala fija")
            shot("22_hojas",panel("Paquete de planos por hojas a escala fija"),detail=True)
        def capture_dxf():
            expand("Control geométrico del DXF")
            shot("23_control_dxf",panel("Control geométrico del DXF"),detail=True)
        def capture_integridad():
            expand("Control de integridad de exportaciones")
            shot("24_integridad",panel("Control de integridad de exportaciones"),detail=True)
        def capture_paper():
            loc=page.get_by_role("button",name="Imagen PNG",exact=True)
            loc.wait_for(timeout=20000)
            with page.expect_download() as dl: loc.click()
            dl.value.save_as(OUT/"27_plano_generado.png")
            records.append({"file":"27_plano_generado.png","source":"Plano PNG exportado por GeoPerfil"})
            expand("Vista previa del plano en papel")
            shot("28_vista_papel",panel("Vista previa del plano en papel"),detail=True)
        optional("PDF",capture_pdf)
        optional("Hojas",capture_hojas)
        optional("DXF",capture_dxf)
        optional("Integridad",capture_integridad)
        optional("Plano",capture_paper)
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
