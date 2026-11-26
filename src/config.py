PALETA_CECRE = {
    "turquesa": "#0097b2",
    "esmeralda": "#01a587",
    "azul": "#1950a3",
    "lima": "#8fc256",
    "acero": "#5c8cab",
    "verde": "#69b42d",
    "texto": "#1E293B",
    "subtexto": "#475569",
    "grilla": "#E2E8F0",
    "fondo_card": "#F8FAFC",
}

COLORES_SERIE = [
    "#0097b2",
    "#01a587",
    "#1950a3",
    "#8fc256",
    "#5c8cab",
    "#69b42d",
]

ORDEN_EDICIONES = ["A-24", "B-24", "C-25", "D-25", "A-26", "B-26"]

EDICION_A_PERIODO = {
    "A-24": 202404,
    "B-24": 202408,
    "C-25": 202504,
    "D-25": 202510,
    "A-26": 202602,
    "B-26": 202608,
}

FACTOR_TRAMO_ABIERTO_SUP = 1.25

COLUMNAS_SELECCIONADAS = [
    "Edicion", "ID", "s1p2_GeneroEnc", "EdadEncIntervalo", "EdadEncNum",
    "s4p14_IngresoFamiliar", "s4p15_IngresoIndividual",
    "s4p1_Sueldos", "s4p1_Alquileres", "s4p1_Intereses", "s4p1_Ganancias",
    "s4p1_Jubilación", "s4p1_SegDesempleo", "s4p1_AUPH",
    "s4p2_PlanNacional", "s4p2_PlanProvincial", "s4p2_PlanMunicipal",
    "s4p2_PlanOtro", "s4p2_AyudaAllegados",
    "s4p3_Descapitalización", "s4p3_Refinanciamiento", "s4p3_Endeudamiento",
    "s4p4_CapacidadAhorro", "s4p5_Hambre",
    "s4p6_SituacionEcoReciente", "s4p6_SituacionEcoPadres", "s4p8_Clase",
    "s4p10_TV", "s4p10_Lavarropas", "s4p10_Lavavajillas", "s4p10_Microondas",
    "s4p10_Aire", "s4p10_Freezer", "s4p10_Alarma", "s4p10_Internet",
    "s4p10_motoElectrica", "s4p10_autoElectrico", "s4p10_monoElectrico",
    "s4p11_Auto", "s4p13_personalDomestico",
    "PONDH", "PONDPGE",
]

FUENTES_MAP = {
    "s4p1_Sueldos": "Sueldos / salarios",
    "s4p1_Jubilación": "Jubilación / pensión",
    "s4p1_Ganancias": "Ganancias / cuenta propia",
    "s4p1_AUPH": "AUH / asignaciones",
    "s4p1_Alquileres": "Alquileres",
    "s4p1_Intereses": "Intereses / rentas fin.",
    "s4p1_SegDesempleo": "Seguro de desempleo",
}

ESTRES_MAP = {
    "s4p3_Refinanciamiento": "Refinanciamiento de deudas",
    "s4p3_Descapitalización": "Descapitalización (venta/ahorros)",
    "s4p3_Endeudamiento": "Endeudamiento",
    "s4p2_PlanNacional": "Plan social nacional",
    "s4p2_AyudaAllegados": "Ayuda de familiares/allegados",
}
