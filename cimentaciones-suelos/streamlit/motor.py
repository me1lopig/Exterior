"""Transcripción de las dos réplicas HTML. Unidades de entrada según sus formularios."""

from math import atan, exp, isfinite, log, pi, radians, sin, sqrt, tan
from types import SimpleNamespace


def validar(p, losa):
    if min([p.asiento, *p.anchos]) <= 0:
        raise ValueError("El asiento y todos los anchos deben ser positivos.")
    if not losa and min(p.largo, p.largoAsiento) < max(p.anchos):
        raise ValueError(
            "Ambos largos deben ser iguales o mayores que el ancho máximo."
        )
    if (
        min(
            p.D,
            p.nf,
            p.gradiente,
            p.c,
            p.gammaSum,
            p.gammaAp,
            p.gammaSup,
            p.altura,
            p.cu0,
            p.cu1,
            p.z0,
            p.z1,
        )
        < 0
    ):
        raise ValueError("Revise los parámetros del terreno. Hay valores negativos.")
    if not (0 <= p.phi < 45 and 0 <= p.beta < 45):
        raise ValueError("Los ángulos deben estar entre 0° y menos de 45°.")
    if p.sinDrenaje and p.cuVariable and p.z1 <= p.z0:
        raise ValueError("Para cu variable se requiere z₁ > z₀.")
    if p.flujo and p.gammaSum < 10 * p.gradiente:
        raise ValueError("El flujo produce un peso específico efectivo negativo.")
    if not p.estratos:
        raise ValueError("Introduzca al menos un estrato con nombre.")
    previo = 0
    for nombre, inicio, fin, modulo, nu in p.estratos:
        if not all(
            isinstance(x, (int, float)) and isfinite(x)
            for x in (inicio, fin, modulo, nu)
        ):
            raise ValueError(f"Complete todos los datos de {nombre}.")
        if inicio < 0 or fin <= inicio or abs(inicio - previo) > 1e-8:
            raise ValueError(
                f"Revise {nombre}. Los estratos deben ser consecutivos desde 0 m."
            )
        if modulo <= 0 or not 0 <= nu < 0.5:
            raise ValueError(f"Revise {nombre}. Se exige E > 0 y 0 ≤ ν < 0,5.")
        previo = fin


def asiento_unitario(B, L, estratos, losa):
    n = L / B
    total = 0
    for _, inicio, fin, E, nu in estratos:

        def influencia(z):
            m = z / B
            t = sqrt(1 + n * n + m * m)
            f1 = (log((t + n) / (t - n)) + n * log((t + 1) / (t - 1))) / pi
            f2 = m / pi * atan(n / (t * m)) if m else 0
            return (1 - nu**2) * f1 - (1 - nu - (1 if losa else 2) * nu**2) * f2

        total += B / (2 * E) * (influencia(inicio) - influencia(fin)) * 100
    return total * (2 if losa else 1)


def calcular(datos, losa):
    p = SimpleNamespace(**datos)
    validar(p, losa)
    phi, beta = radians(p.phi), radians(p.beta)
    nq = tan(pi / 4 + phi / 2) ** 2 * exp(pi * tan(phi))
    nc = (nq - 1) / tan(phi) if phi else pi + 2
    ng = 1.5 * (nq - 1) * tan(phi)
    q0 = p.gammaSup * p.altura if p.sobrecarga else 0
    tc = 1 if p.talud else exp(-2 * beta * tan(phi))
    tq = 1 if p.talud else 1 - sin(2 * beta)
    fs = 2 if p.situacion == "extraordinaria" else 3
    factores = {
        "Nc": nc,
        "Nq": nq,
        "Nγ": ng,
        "tc": tc,
        "tq = tγ": tq,
        "q₀ (kPa)": q0,
        "γR": fs,
        "2βcu (kPa)": 2 * beta * p.c,
    }
    filas = []
    espesor = sum(e[2] - e[1] for e in p.estratos)
    for B in p.anchos:
        c = p.c
        if p.sinDrenaje and p.cuVariable:
            c = min(2 * p.cu0, (p.cu1 - p.cu0) / (p.z1 - p.z0) * (p.D + B / 4) + p.cu0)
        gamma = (
            p.gammaSum - 10 * p.gradiente
            if p.flujo
            else p.gammaSum + max(0, min(p.nf - p.D, B)) / B * (p.gammaAp - p.gammaSum)
        )
        dc = 1 + 0.34 * atan(p.D / B) if p.resistenciaSuperior else 1
        dq = 1
        if p.resistenciaSuperior and p.phi >= 1:
            dq += 2 * nq / nc * (1 - sin(phi)) ** 2 * atan(min(p.D, 2 * B) / B)
        for forma in (["Losa"] if losa else ["Cuadrada", "Corrida"]):
            corrida = forma == "Corrida"
            ratio = B / p.largo if corrida else 1
            sc = 1 + 0.2 * ratio if corrida and not p.circular else 1.2
            sq = 1.2 if p.circular else 1 + 1.5 * tan(phi) * ratio
            sg = (0.6 if p.circular else 1 - 0.3 * ratio) if corrida else 0.7
            hund = (
                (
                    c * nc * dc * sc * tc
                    + q0 * nq * dq * sq * tq
                    + 0.5 * B * gamma * ng * sg * tq
                )
                / fs
                / 1000
            )
            s = asiento_unitario(B, p.largoAsiento if corrida else B, p.estratos, losa)
            if s <= 0 or not isfinite(s):
                raise ValueError(
                    "Asiento unitario no válido. Revise las dimensiones y los estratos."
                )
            asiento = p.asiento / (s if losa else 2 * s)
            servicio = min(hund, asiento)
            ks = (servicio if losa else asiento) / (p.asiento / 100)
            filas.append(
                {
                    "B* (m)": B,
                    "Forma": forma,
                    "Hundimiento": hund,
                    "Asientos": asiento,
                    "Servicio": servicio,
                    "Limita": "Asientos" if asiento < hund else "Hundimiento",
                    "Ks": ks,
                    "Ksp30": ks * B / 0.3,
                    "Espesor > 2B": "Sí" if espesor > 2 * B else "No",
                    "ck (kPa)": c,
                    "γk (kN/m³)": gamma,
                    "dc": dc,
                    "dq": dq,
                }
            )
    return factores, filas
