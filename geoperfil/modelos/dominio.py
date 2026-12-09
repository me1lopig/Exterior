"""Estructuras de datos serializables del proyecto geologico 2D."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
import math
from typing import Any
from perfil_geologico.calculos.laboratorio import CAMPOS_LABORATORIO, LABORATORIO_PREDETERMINADO


@dataclass(slots=True)
class VerticeContacto:
    """Vertice de un contacto en coordenadas de perfil."""

    s_m: float
    z_m: float
    origen: str = "interpretado"
    referencia: str = ""
    interfaz_id: str = ""


@dataclass(slots=True)
class Contacto:
    """Polilinea que separa dos unidades geologicas."""

    contacto_id: str
    nombre: str
    unidad_superior: str
    unidad_inferior: str
    color: str = "#334155"
    vertices: list[VerticeContacto] = field(default_factory=list)
    visible: bool = True
    bloqueado: bool = False
    evidencia: str = "interpretado"
    incertidumbre_m: float = 0.0

    def ordenar(self) -> None:
        """Valida coordenadas conservando el orden topologico de dibujo.

        El nombre del metodo se mantiene por compatibilidad con proyectos 0.1.
        No se ordena por abscisa porque una lente puede volver sobre si misma.
        """
        if any(not math.isfinite(punto.s_m) or not math.isfinite(punto.z_m) for punto in self.vertices):
            raise ValueError(f"El contacto {self.contacto_id} contiene coordenadas no finitas.")


def opciones_exportacion(valor=None):
    """Preferencias de presentación, compatibles con proyectos anteriores."""
    v = valor if isinstance(valor, dict) else {}
    p = {
        "papel": "A3", "orientacion": "horizontal", "dpi": 300,
        "ancho_mm": 420.0, "alto_mm": 297.0, "transparente": False,
        "cajetin": True, "leyenda": True, "cuadricula": True, "escala_grafica": True,
        "tablas_html": True, "resumen_unidades": True, "incidencias": True,
        "incluir_originales": False, "escalas_independientes": False, "plano": "GEO-01", "revision": "00", "observaciones": "",
        "peticionario": "", "expediente": "", "titulo_plano": "PERFIL GEOLÓGICO",
        "fecha_plano": "", "hoja": "1 de 1", "modo_encaje": "ajustar",
    }
    for k, defecto in list(p.items()):
        x = v.get(k, defecto)
        if isinstance(defecto, bool):
            p[k] = x if isinstance(x, bool) else defecto
        elif isinstance(defecto, str):
            p[k] = str(x)[:2000]
        elif isinstance(defecto, (int, float)):
            try:
                n = float(x)
                p[k] = n if math.isfinite(n) else defecto
            except (TypeError, ValueError):
                pass
    if p["modo_encaje"] not in ("ajustar","escala_fija","papel_auto"):
        p["modo_encaje"] = "ajustar"
    if p["papel"] not in ("A4", "A3", "A2", "A1", "A0", "Personalizado"):
        p["papel"] = "A3"
    if p["orientacion"] not in ("horizontal", "vertical"):
        p["orientacion"] = "horizontal"
    p["dpi"] = int(p["dpi"]) if p["dpi"] in (150, 300, 600) else 300
    for k in ("ancho_mm", "alto_mm"):
        p[k] = max(100.0, min(1200.0, p[k]))
    return p


@dataclass(slots=True)
class Proyecto:
    """Metadatos y estado persistente de un perfil."""

    nombre: str = "Perfil geologico - Caso demostrativo"
    localizacion: str = ""
    autor: str = ""
    sistema_referencia: str = "ETRS89 / UTM"
    corredor_m: float = 50.0
    escala_horizontal: float = 100.0
    escala_vertical: float = 100.0
    exageracion_vertical: float = 1.0
    extension_modo: str = "eje_completo"
    margen_pk_m: float = 10.0
    pk_inicio_m: float = 0.0
    pk_fin_m: float = 100.0
    guitarra_paso_m: float = 50.0
    capas: dict[str, bool] = field(default_factory=lambda: {
        'terreno': True, 'sondeos': True, 'contactos': True,
        'rellenos': True, 'penetracion': True, 'guitarra': True, 'escalas_penetracion': True,
        'spt': True, 'muestras': False, 'laboratorio': False,
        'lito_vertical': True, 'lito_horizontal': True, 'lito_relleno': True,
    })
    exportacion: dict[str, Any] = field(default_factory=opciones_exportacion)
    modo_sondeos: str = 'interpretado'
    texto_general_pt: int = 10
    texto_ensayos_pt: int = 9
    texto_guitarra_pt: int = 8
    campos_laboratorio: list[str] = field(default_factory=lambda: list(LABORATORIO_PREDETERMINADO))
    escala_penetracion_m_golpe: float = 0.12
    contactos: list[Contacto] = field(default_factory=list)
    zonas: list[dict[str, Any]] = field(default_factory=list)
    hipotesis: list[dict[str, Any]] = field(default_factory=list)
    version_formato: str = "2.0"

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Proyecto":
        exageracion = float(data.get("exageracion_vertical", 5.0))
        if not math.isfinite(exageracion) or exageracion <= 0:
            raise ValueError("La exageracion vertical debe ser positiva y finita.")
        escala_horizontal = float(data.get("escala_horizontal", 1000.0))
        escala_vertical = float(
            data.get("escala_vertical", escala_horizontal / exageracion)
        )
        if not all(math.isfinite(valor) and valor > 0 for valor in (escala_horizontal, escala_vertical)):
            raise ValueError("Las escalas horizontal y vertical deben ser positivas y finitas.")
        contactos = []
        for bruto in data.get("contactos", []):
            vertices = [
                VerticeContacto(
                    s_m=float(punto["s_m"]),
                    z_m=float(punto["z_m"]),
                    origen=str(punto.get("origen", "interpretado")),
                    referencia=str(punto.get("referencia", "")),
                    interfaz_id=str(punto.get("interfaz_id", "")),
                )
                for punto in bruto.get("vertices", [])
            ]
            contacto = Contacto(
                contacto_id=bruto["contacto_id"],
                nombre=bruto["nombre"],
                unidad_superior=bruto["unidad_superior"],
                unidad_inferior=bruto["unidad_inferior"],
                color=bruto.get("color", "#334155"),
                vertices=vertices,
                visible=bool(bruto.get("visible", True)),
                bloqueado=bool(bruto.get("bloqueado", False)),
                evidencia=str(bruto.get("evidencia", "interpretado")),
                incertidumbre_m=max(0.0, float(bruto.get("incertidumbre_m", 0.0))),
            )
            contacto.ordenar()
            contactos.append(contacto)
        return cls(
            nombre=data.get("nombre", "Perfil geologico"),
            localizacion=data.get("localizacion", ""),
            autor=data.get("autor", ""),
            sistema_referencia=data.get("sistema_referencia", "ETRS89 / UTM"),
            corredor_m=float(data.get("corredor_m", 50.0)),
            escala_horizontal=escala_horizontal,
            escala_vertical=escala_vertical,
            exageracion_vertical=exageracion,
            extension_modo=str(data.get("extension_modo", "eje_completo")),
            margen_pk_m=float(data.get("margen_pk_m", 10.0)),
            pk_inicio_m=float(data.get("pk_inicio_m", 0.0)),
            pk_fin_m=float(data.get("pk_fin_m", 100.0)),
            guitarra_paso_m=float(data.get("guitarra_paso_m", 50.0)),
            capas={**cls().capas, **{str(k):bool(v) for k,v in data.get('capas',{}).items()}},
            exportacion=opciones_exportacion(data.get('exportacion')),
            modo_sondeos=data.get('modo_sondeos', 'interpretado') if data.get('modo_sondeos', 'interpretado') in ('original','sin_relleno','interpretado') else 'interpretado',
            texto_general_pt=max(6,min(18,int(data.get('texto_general_pt',10)))),
            texto_ensayos_pt=max(6,min(18,int(data.get('texto_ensayos_pt',9)))),
            texto_guitarra_pt=max(6,min(18,int(data.get('texto_guitarra_pt',8)))),
            campos_laboratorio=[x for x in data.get('campos_laboratorio', LABORATORIO_PREDETERMINADO) if x in CAMPOS_LABORATORIO],
            escala_penetracion_m_golpe=max(0.005,min(1.0,float(data.get('escala_penetracion_m_golpe',0.12)))),
            contactos=contactos,
            zonas=list(data.get("zonas", [])),
            hipotesis=list(data.get("hipotesis", [])),
            version_formato=str(data.get("version_formato", "1.2")),
        )


