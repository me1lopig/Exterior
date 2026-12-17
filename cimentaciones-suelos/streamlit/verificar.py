from unittest.mock import patch
from streamlit.testing.v1 import AppTest
import sys
from pathlib import Path

raiz = Path(__file__).resolve().parent.parent
import zapatas, losas
from motor import calcular
import json, subprocess, math

for mod in (zapatas, losas):
    losa = mod == losas
    src = (
        raiz / ("Losas_replica_Excel.html" if losa else "Zapatas_replica_Excel.html")
    ).read_text(encoding="utf-8")
    js = src[src.index("function calcular") :].split("</script>")[0]
    base = {
        k: (v[1] == "1" if v[1] in ("0", "1") else v[1]) for k, v in mod.CAMPOS.items()
    }
    base.update(anchos=mod.ANCHOS, estratos=mod.ESTRATOS)
    for cambios in [
        {},
        dict(phi=0, sinDrenaje=True, cuVariable=True, talud=True),
        dict(
            flujo=True,
            beta=12,
            resistenciaSuperior=True,
            situacion="extraordinaria",
            circular=not base["circular"],
            sobrecarga=True,
        ),
        dict(
            asiento=0.2,
            nf=1,
            phi=15,
            estratos=[["A", 0, 1.5, 30, 0.2], ["B", 1.5, 40, 16, 0.33]],
        ),
    ]:
        p = base | cambios
        f, r = calcular(p, losa)
        q = p | {
            "estratos": [
                dict(activo=True, inicio=a, fin=b, E=e, nu=n)
                for _, a, b, e, n in p["estratos"]
            ]
        }
        if losa:
            q.update(largo=45, largoAsiento=45)
        ref = json.loads(
            subprocess.check_output(
                [
                    "node",
                    "-e",
                    js
                    + "\nconsole.log(JSON.stringify(calcular("
                    + json.dumps(q)
                    + ")))",
                ]
            )
        )
        for row in r:
            x = ref["filas"][p["anchos"].index(row["B* (m)"])][
                "corrida" if row["Forma"] == "Corrida" else "cuadrada"
            ]
            for k, v in zip(
                ["Hundimiento", "Asientos", "Servicio", "Ks", "Ksp30"],
                ["hund", "asiento", "servicio", "ks", "ksp"],
            ):
                assert math.isclose(row[k], x[v], rel_tol=1e-10)
            assert row["Limita"] == x["limite"]
    print(mod.__name__, "JS OK")
    with patch("streamlit.download_button") as descarga:
        app = AppTest.from_file(mod.__file__).run(timeout=15)
        from io import BytesIO
        from zipfile import ZipFile

        assert descarga.call_count == 3
        generar_pdf, generar_word, informe = [
            c.args[1] for c in descarga.call_args_list
        ]
        assert generar_pdf().startswith(b"%PDF-")
        with ZipFile(BytesIO(generar_word())) as archivo:
            assert sum(k.startswith("word/media/") for k in archivo.namelist()) == (
                3 if losa else 4
            )
            assert b"Presiones (MPa)" in archivo.read("word/document.xml")
        assert informe.count("<svg ") == (3 if losa else 4)
        assert informe.count("<polyline ") == (5 if losa else 10)
        assert "Ancho equivalente B* (m)" in informe
    assert not app.exception and not app.error and len(app.dataframe) >= 5
    app.number_input(key="asiento").set_value(0.0).run()
    assert app.error and not app.exception
    app.button[0].click().run()
    assert not app.error and not app.exception
    print("UI OK")
