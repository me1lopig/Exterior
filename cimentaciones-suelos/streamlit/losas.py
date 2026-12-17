from interfaz import mostrar

CAMPOS = {
    "peticionario": ["Peticionario", ""],
    "trabajo": ["Trabajo", ""],
    "expediente": ["Expediente", ""],
    "sinDrenaje": [
        "Situación",
        "0",
        {
            "0": "Persistente a largo plazo",
            "1": "Transitoria a corto plazo (sin drenaje)",
        },
    ],
    "circular": [
        "Forma de cimentación",
        "1",
        {"0": "Rectangular / cuadrada equivalente", "1": "Circular"},
    ],
    "D": ["Profundidad de base D m", 0.5],
    "nf": ["Nivel freático desde superficie m", 15.0],
    "flujo": ["Flujo ascendente", "0", {"0": "No", "1": "Sí"}],
    "gradiente": ["Gradiente vertical iᵥ", 0.4],
    "beta": ["Inclinación del terreno β °", 0.0],
    "talud": ["Talud transitorio sin drenaje", "0", {"0": "No", "1": "Sí"}],
    "situacion": [
        "Situación para seguridad",
        "persistente",
        {
            "persistente": "Persistente",
            "transitoria": "Transitoria",
            "extraordinaria": "Extraordinaria",
        },
    ],
    "phi": ["Ángulo de rozamiento φk °", 30.0],
    "c": ["Cohesión ck / cu kPa", 5.0],
    "cuVariable": ["cu aumenta linealmente", "0", {"0": "No", "1": "Sí"}],
    "z0": ["z₀ m", 0.0],
    "cu0": ["cu₀ kPa", 5.0],
    "z1": ["z₁ m", 10.0],
    "cu1": ["cu₁ kPa", 10.0],
    "gammaSum": ["Peso específico sumergido γ′ kN/m³", 19.0],
    "gammaAp": ["Peso específico aparente γap kN/m³", 19.0],
    "sobrecarga": ["Considerar sobrecarga", "0", {"0": "No", "1": "Sí"}],
    "gammaSup": ["γap superior kN/m³", 20.0],
    "altura": ["Altura H m", 0.6],
    "resistenciaSuperior": ["Resistencia sobre la base", "0", {"0": "No", "1": "Sí"}],
    "asiento": ["Asiento admisible cm", 3.5],
}
ANCHOS = [10, 20, 30, 35, 45]
ESTRATOS = [["UG-02", 0, 30, 50, 0.3]]
NOTAS = [
    "La macro original busca la presión para un asiento de esquina igual a la mitad del admisible. Esa hipótesis no equivale en general al cálculo del asiento central por superposición.",
    "El balasto reproduce el Excel: presión de servicio dividida por asiento admisible; Ksp30 = Ks·B/0,30 sin diferenciar el tipo de suelo. La media del Excel utiliza únicamente las cuatro primeras anchuras.",
    "El asiento reproduce el coeficiente 1 − ν − ν² de este libro; difiere del usado en el Excel de zapatas. La losa se idealiza cuadrada aun al seleccionar forma circular.",
    "La hoja muestra 2βcu para talud transitorio pero no lo descuenta en el resultado. Los factores de inclinación de carga son unitarios.",
    "Las presiones por asiento se recalculan automáticamente mediante proporcionalidad elástica; Excel requiere ejecutar Buscar objetivo y puede guardar resultados anteriores o sujetos a su tolerancia.",
    "Las fórmulas reproducidas requieren revisión técnica antes de su uso y no incluyen consolidación diferida ni plastificación.",
]

if __name__ == "__main__":
    mostrar("Losas", CAMPOS, ANCHOS, ESTRATOS, NOTAS)
