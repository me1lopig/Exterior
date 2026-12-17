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
    "circular": ["Forma de la cimentación", "0", {"0": "Rectangular", "1": "Circular"}],
    "largo": ["Largo equivalente L* m", 1000.0],
    "D": ["Profundidad de la base D m", 0.5],
    "nf": ["Nivel freático desde superficie m", 3.5],
    "flujo": ["Flujo ascendente", "0", {"0": "No", "1": "Sí"}],
    "gradiente": ["Gradiente vertical iᵥ", 0.4],
    "beta": ["Inclinación del terreno β °", 0.0],
    "talud": ["Talud transitorio sin drenaje", "0", {"0": "No", "1": "Sí"}],
    "situacion": [
        "Situación para factor de seguridad",
        "transitoria",
        {
            "transitoria": "Transitoria",
            "persistente": "Persistente",
            "extraordinaria": "Extraordinaria",
        },
    ],
    "phi": ["Ángulo de rozamiento φk °", 30.0],
    "c": ["Cohesión ck / cu kPa", 0.0],
    "cuVariable": ["cu aumenta linealmente", "0", {"0": "No", "1": "Sí"}],
    "z0": ["z₀ m", 0.0],
    "cu0": ["cu₀ kPa", 50.0],
    "z1": ["z₁ m", 10.0],
    "cu1": ["cu₁ kPa", 150.0],
    "gammaSum": ["Peso específico sumergido γ′ kN/m³", 8.0],
    "gammaAp": ["Peso específico aparente γap kN/m³", 18.0],
    "sobrecarga": ["Considerar sobrecarga", "1", {"1": "Sí", "0": "No"}],
    "gammaSup": ["γap superior kN/m³", 18.0],
    "altura": ["Altura H m", 0.5],
    "resistenciaSuperior": [
        "Resistencia del terreno sobre la base",
        "0",
        {"0": "No", "1": "Sí"},
    ],
    "asiento": ["Asiento admisible cm", 5.0],
    "largoAsiento": ["Largo zapata corrida m", 100.0],
}
ANCHOS = [1.5, 2, 2.5, 3, 3.5]
ESTRATOS = [["UG-02", 0, 2.5, 15, 0.3], ["UG-03", 2.5, 10, 30, 0.3]]
NOTAS = [
    "La macro original busca la presión para un asiento de esquina igual a la mitad del admisible. Esa hipótesis no equivale en general al cálculo del asiento central por superposición.",
    "El balasto reproduce el Excel: presión por asientos dividida por asiento admisible; Ksp30 = Ks·B/0,30 para ambas formas y sin diferenciar el tipo de suelo. No es una validación de la conversión.",
    "La hoja muestra 2βcu para talud transitorio pero no lo descuenta en el resultado. Los factores de inclinación de carga son unitarios.",
    "Las presiones por asiento se recalculan automáticamente mediante proporcionalidad elástica; Excel requiere ejecutar Buscar objetivo y puede guardar resultados anteriores o sujetos a su tolerancia.",
    "Las fórmulas reproducidas requieren revisión técnica antes de su uso y no incluyen consolidación diferida ni plastificación.",
]

if __name__ == "__main__":
    mostrar("Zapatas", CAMPOS, ANCHOS, ESTRATOS, NOTAS)
