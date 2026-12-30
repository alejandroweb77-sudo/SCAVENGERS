"""Parámetros del simulador.

Las constantes físicas y químicas son las publicadas (con su fuente al lado
o en ``quimica.py``). Las tasas biológicas son valores típicos de la
literatura, elegidos dentro de sus rangos para que el ecosistema se sostenga;
la criatura sigue siendo un modelo, no una especie real. Todo está junto acá
para poder calibrarlo sin tocar la lógica.
"""

from __future__ import annotations

from dataclasses import dataclass, field

TICKS_POR_HORA = 60          # 1 tick = 1 minuto de juego
TICKS_POR_DIA = 24 * TICKS_POR_HORA  # 1.440


@dataclass(frozen=True)
class Zona:
    """Bandas de una variable del ambiente.

    ``seguro`` es el intervalo cómodo. Fuera de ``limite`` hay colapso.
    Entre los dos hay riesgo.
    """

    seguro: tuple[float, float]
    limite: tuple[float, float]


@dataclass
class Config:
    # --- Grilla -----------------------------------------------------------
    lado: int = 32                 # grilla de 32×32 celdas
    lado_sector: int = 8           # sectores de 8×8 → 4×4 = 16 sectores

    # --- Luz ----------------------------------------------------------------
    hora_amanecer: int = 6
    hora_anochecer: int = 18

    # --- El ecosistema como objeto físico ------------------------------------
    # Una bandeja de agua salobre de 32 × 32 cm y 2 cm de profundidad (≈ 2 L):
    # cada celda es 1 cm². Las leyes de abajo se aplican a esa escala.
    dx_m: float = 0.01                # lado de una celda
    profundidad_m: float = 0.02       # profundidad del agua (baja si se evapora)
    ticks_por_paso_fisico: int = 5    # calor, química y difusión cada 5 min de juego

    # --- Relieve del fondo ------------------------------------------------------
    # El fondo no es plano: lomas, cuencas y pendientes, distintas en cada semilla. La
    # profundidad de cada celda es el nivel del agua menos la altura del fondo ahí.
    relieve_mm: float = 8.0           # altura máxima del fondo sobre (o bajo) la media: el agua va
                                      # de unos 12 mm sobre las lomas a unos 28 mm en las cuencas
    profundidad_minima_m: float = 0.002   # una loma nunca queda del todo seca
    # Luz en el fondo: Beer-Lambert con el agua turbia de un ecosistema (Kirk 2011: 1–5 m⁻¹ en lagos
    # claros, 20–50 en estanques con algas y materia en suspensión).
    atenuacion_luz_m: float = 30.0
    # Los restos (desechos, pellets y, más despacio, el sedimento fino) se deslizan cuesta abajo:
    # cada uno se corre hacia la vecina más baja a una tasa proporcional a la pendiente que
    # supera la de reposo. Con pendiente 0,15 tarda unas 4 h en pasar de celda.
    deslizamiento_s: float = 4.6e-4   # por segundo y por unidad de pendiente
    pendiente_reposo: float = 0.01    # más plano que esto, nada se mueve
    deslizamiento_sedimento: float = 0.15   # el sedimento fino se mueve así de más lento

    # --- Calor (ecuación de difusión + ley de enfriamiento de Newton) -------
    temp_aire: float = 19.0           # sala, °C
    calor_lampara_w_m2: float = 24.0  # calor medio que da la lámpara de día (≈ +2 °C, más en el centro)
    coef_calor_w_m2k: float = 12.0    # pérdida de calor hacia la sala: convección + radiación +
                                      # evaporación (valores típicos 5–25 W/m²K, Incropera cap. 9).
                                      # Con 2 cm de agua da una constante de tiempo de ≈ 2 h.
    difusividad_termica: float = 1.43e-7   # m²/s, agua a 20 °C (CRC Handbook)
    mezcla_m2_s: float = 1.0e-7            # mezcla por corrientes de convección lentas (agua quieta)
    difusion_solutos: float = 2.0e-9       # m²/s: O2 2,1e-9, NH4⁺ 2,0e-9, NaCl 1,5e-9 (CRC Handbook)
    difusion_algas: float = 5.6e-9         # el biofilm se extiende muy despacio al crecer
    temp_max_ajuste_total: float = 8.0  # tope del calefactor/enfriador del agente (°C equivalentes)

    # --- Gases (ley de Henry + intercambio por la superficie) ---------------
    pco2_aire_uatm: float = 420.0     # CO2 del aire (NOAA, Mauna Loa 2024)
    k600_quieto_cm_h: float = 2.0     # agua quieta de interior (≈ 1–3 cm/h)
    k600_aireado_cm_h: float = 12.0   # con aireador de burbujas
    humedad_aire: float = 0.6
    evaporacion_mm_dia_kpa: float = 2.67   # Dalton: ≈ 2,5 mm/día a 20 °C con 60 % de humedad
    reposicion_mm_min: float = 0.5    # el rellenador automático repone agua dulce así de rápido

    # --- Química inicial y agua nueva ----------------------------------------
    alcalinidad_inicial: float = 2.0  # mmol/kg (agua dura moderada)
    sal_agua_nueva: float = 10.0      # g/kg: la mezcla salobre que se usa en los cambios de agua
    amonio_inicial: float = 0.05      # mg N/L (NH4⁺ + NH3)
    nitrito_inicial: float = 0.02
    nitrato_inicial: float = 1.0
    desechos_inicial: float = 0.3     # N orgánico (restos, heces), mg N/L

    # --- Comida: biofilm de algas (crece con luz, hace fotosíntesis) --------
    n_algas_por_cobertura: float = 10.0   # mg N/L que hay en una celda cubierta del todo
    comida_crecimiento: float = 0.0015    # tasa logística por tick con luz plena (≈ 2,2/día a 20 °C,
                                          # típico de microalgas: Eppley 1972)
    comida_capacidad_min: float = 0.1     # capacidad de carga en zonas pobres
    comida_capacidad_max: float = 0.75    # capacidad de carga en zonas fértiles
    comida_ks_n: float = 0.05             # mg N/L: media saturación por nitrógeno (Monod)
    comida_preferencia_amonio: float = 3.0  # las algas toman antes NH4⁺ que NO3⁻
    comida_respiracion_dia: float = 0.08  # respiración de mantenimiento a 20 °C
    comida_mortalidad_dia: float = 0.04   # recambio natural: lo muerto pasa a desechos
    comida_hacinamiento_dia: float = 1.5  # muerte extra por encima de la capacidad (sobrealimentar)
    comida_brote_bordes: float = 0.0004   # rebrote desde los bordes si casi no hay
    comida_muerte_calor: float = 0.0015   # por tick y por °C sobre 25 (límite térmico de estas algas)
    ea_algas_ev: float = 0.32             # fotosíntesis: E ≈ 0,32 eV (Allen y otros 2005)

    # --- Rastro de la criatura y plantas que crecen de él ---------------------
    # Las heces son pellets que se hunden: se pudren en el sedimento, no en el agua.
    # Parte de lo que liberan queda en el agua de poro del sedimento, donde lo toman
    # las raíces de plantas acuáticas (como Ruppia maritima, que vive en agua salobre).
    heces_por_deposito_mg: float = 0.001  # mg N que junta en el intestino antes de dejar un pellet
    rastro_descomposicion_dia: float = 0.35   # pellets → amonio, a 20 °C
    rastro_a_sedimento: float = 0.8       # lo que queda en el sedimento al pudrirse (el resto, al agua)
    sedimento_liberacion_dia: float = 0.02    # el sedimento devuelve amonio al agua despacio
    difusion_sedimento: float = 7.0e-10   # agua de poro con tortuosidad (≈ D/3): los halos se agrandan de a poco
    planta_crecimiento_dia: float = 0.6   # plantas acuáticas de crecimiento rápido (hasta ~0,6/día), a 20 °C
    planta_ks_n: float = 0.05             # mg N/L en el sedimento: la mitad de la respuesta (curva de Hill, n = 2)
    planta_maximo: float = 4.0            # mg N/L de biomasa como máximo en una celda
    planta_mortalidad_dia: float = 0.03   # recambio lento: lo que muere pasa a desechos
    planta_semillas: float = 0.08         # banco de semillas en todo el fondo (mg N/L)
    difusion_planta: float = 3.0e-10       # rizomas que avanzan muy despacio
    planta_sombra: float = 0.6            # cuánto le quita la luz a las algas una planta llena

    # --- Ciclo del nitrógeno -------------------------------------------------
    amonificacion_dia: float = 0.5    # desechos → amonio, a 20 °C
    nitrificacion1_dia: float = 1.0   # NH4⁺ → NO2⁻ (bacterias oxidantes de amonio)
    nitrificacion2_dia: float = 1.2   # NO2⁻ → NO3⁻ (bacterias oxidantes de nitrito)
    ks_o2_mg: float = 0.5             # mg O2/L: las bacterias se frenan sin oxígeno
    ea_bacterias_ev: float = 0.65     # Gillooly y otros 2001

    # --- Zonas (umbrales, en unidades físicas) --------------------------------
    # Comida: colapso solo si no queda nada en toda la placa (el indicador vale 0).
    zona_comida: Zona = field(default_factory=lambda: Zona((0.2, 0.8), (0.005, 1.01)))
    # Sal en g/kg (agua salobre). Antes era 0,3–0,6 en una escala de 0 a 1: es lo mismo × 20.
    zona_sal: Zona = field(default_factory=lambda: Zona((6.0, 12.0), (3.0, 16.0)))
    zona_temperatura: Zona = field(default_factory=lambda: Zona((18.0, 22.0), (15.0, 25.0)))
    # Desechos: N orgánico en mg N/L (restos, heces). Antes 0,3 / 0,6 en escala 0–1: es × 10.
    zona_desechos: Zona = field(default_factory=lambda: Zona((-1.0, 3.0), (-1.0, 6.0)))
    # Oxígeno disuelto, mg/L: menos de 2 es hipoxia (criterio clásico; Diaz y Rosenberg 2008).
    zona_oxigeno: Zona = field(default_factory=lambda: Zona((5.0, 99.0), (2.0, 99.0)))
    # Amoníaco libre (NH3), mg N/L: el tóxico. 0,05 es crónico, 0,5 agudo para invertebrados
    # (rangos de EPA 2013, Aquatic Life Ambient Water Quality Criteria for Ammonia).
    zona_amoniaco: Zona = field(default_factory=lambda: Zona((-1.0, 0.05), (-1.0, 0.5)))
    # Nitrito, mg N/L (Camargo y Alonso 2006 resumen umbrales de 0,1 a 10 según la especie).
    zona_nitrito: Zona = field(default_factory=lambda: Zona((-1.0, 1.0), (-1.0, 5.0)))
    # Nitrato, mg N/L: poco tóxico, se acumula sin cambios de agua (Camargo y otros 2005).
    zona_nitrato: Zona = field(default_factory=lambda: Zona((-1.0, 20.0), (-1.0, 80.0)))
    # pH: 6,5 a 9 es el rango de la EPA para la vida acuática (Quality Criteria for Water 1986).
    zona_ph: Zona = field(default_factory=lambda: Zona((6.5, 9.0), (6.0, 9.5)))
    # Luz: horas seguidas sin oscuridad (o sin luz). Seguro < 24 h, riesgo < 48 h.
    zona_luz: Zona = field(default_factory=lambda: Zona((-1.0, 24.0), (-1.0, 48.0)))
    # Margen para mejorar de zona (histéresis), en las unidades de cada variable.
    histeresis: dict = field(default_factory=lambda: {
        "comida": 0.02, "sal": 0.4, "temperatura": 0.3, "desechos": 0.2, "oxigeno": 0.2,
        "amoniaco": 0.005, "nitrito": 0.1, "nitrato": 2.0, "ph": 0.05, "luz": 0.5})

    # --- Perturbaciones -------------------------------------------------------------
    perturbaciones: bool = True
    dias_entre_perturbaciones: tuple[float, float] = (2.5, 5.0)

    # --- Criatura ---------------------------------------------------------------------
    velocidad: float = 0.12          # celdas por tick al avanzar
    velocidad_lenta: float = 0.06    # con energía > 0.85 (sobrealimentada)
    tasa_comer: float = 0.003        # energía por tick = tasa × comida de la celda × apetito
    ideal_energia: float = 0.7
    # Sal interna normalizada: osmolalidad interna / la de 20 g/kg. El ideal es la
    # isosmótica: la sal del agua con la que no gasta nada en regularse (10 g/kg).
    ideal_sal: float = 0.5           # se recalcula: sal_isosmotica / sal_escala
    sal_escala: float = 20.0         # g/kg que equivalen a sal interna 1
    sal_isosmotica: float = 10.0     # g/kg
    ideal_cansancio: float = 0.2
    ideal_estres: float = 0.1
    ganancia_quimiotaxis: float = 25.0  # cuánto pesa el gradiente en la prob. de girar
    ventana_gradiente: int = 8          # ticks hacia atrás para medir la tasa de cambio
    respawn_ticks: int = TICKS_POR_DIA  # mundo perpetuo: otra criatura a las 24 h
    ganancia_refugio: float = 3.0    # cuánto la guían las plantas cuando busca dónde dormir
    refugio_umbral: float = 0.15     # mg N/L de planta que ya le sirven de refugio para dormir
    asimilacion: float = 0.8         # lo que aprovecha de lo que come; el resto son heces
    escala_cuerpo: float = 4.0       # cuántas celdas de algas son una unidad de energía: un animal de
                                     # ~0,3 g, que pasta surcos visibles y deja su rastro
    ea_criatura_ev: float = 0.65     # su metabolismo sigue a Arrhenius (Gillooly y otros 2001)
    costo_osmotico: float = 0.03     # gasto extra por cada g/kg de distancia a su sal isosmótica
    o2_hipoxia: float = 3.0          # mg/L: con menos le cuesta moverse y se estresa
    profundidad_preferida_m: float = 0.017  # le gusta el agua algo baja: más luz y más algas
    ganancia_profundidad: float = 1.5       # saciada, cuánto gira si se aleja de su profundidad preferida
    ganancia_cuenca: float = 15.0           # estresada (más de 0,3), cuánto gira si baja hacia una cuenca

    # --- Reproducción: Daphnia magna (pulga de agua) ----------------------------------------
    # Partenogénesis cíclica: con buenas condiciones las hembras paren clones (hijas); con
    # estrés (hacinamiento, hambre, frío, amoníaco o poco oxígeno) paren machos y, si hay un
    # macho cerca, ponen efipios: huevos de resistencia sexuales que eclosionan después.
    # Tiempos a 20 °C; todos se aceleran con la temperatura (Arrhenius, Q10 ≈ 2,4: el
    # desarrollo de los cladóceros tiene Q10 de 2 a 3, Bottrell y otros 1976).
    reproduccion: bool = True
    madurez_dias: float = 6.0        # primera puesta a los 5–10 días a 20 °C (Ebert 2005, cap. 2)
    intervalo_cria_dias: float = 3.0  # una puesta por estadio adulto, ≈ 3 días a 20 °C (Ebert 2005)
    vida_media_dias: float = 30.0    # unas semanas; 40–60 días en laboratorio con comida de sobra a
    vida_sd_dias: float = 5.0        # 20 °C (Pietrzak y otros 2010), menos con calor y estrés
    neonato_cuerpo: float = 0.25     # masa de una cría al nacer, relativa a la adulta
    neonato_energia: float = 0.5     # reserva con la que nace (fracción de su cuerpo)
    max_crias_por_puesta: int = 4    # a escala: una puesta real es de 5 a 20 crías (Ebert 2005)
    reserva_min_cria: float = 0.5    # la madre no pone clones si le quedaría menos que esto
    macho_cuerpo: float = 0.6        # los machos son más chicos (Ebert 2005)
    radio_macho: float = 6.0         # celdas: un macho a esta distancia la encuentra y la fecunda
    diapausa_min_dias: float = 6.0   # un efipio espera al menos esto antes de poder eclosionar
    eclosion_por_dia: float = 0.5    # después, con luz, 15–25 °C y oxígeno, eclosiona a esta tasa
    poblacion_maxima: int = 24       # tope duro, por rendimiento (la capacidad real sale de la física)
    mutacion: float = 1.0            # escala de las mutaciones de cada gen (0 = sin mutar)

    # --- Cianobacterias: Nodularia spumigena --------------------------------------------
    # La cianobacteria de las floraciones del Báltico: filamentos con vesículas de gas (flotan
    # de día), heterocistos que fijan N2 cuando falta nitrógeno en el agua, y acinetos (células
    # de resistencia) que esperan en el fondo. Agua salobre de 5 a 20 g/kg.
    ciano_mu_dia: float = 0.6        # crecimiento máximo por día a 25 °C; 0,3–0,7 (Lehtimäki y otros 1997)
    ciano_ea_ev: float = 0.8         # Q10 ≈ 3: les gusta el calor más que a las algas (Paerl y Huisman 2008)
    ciano_t_optima: float = 28.0     # por encima, el crecimiento cae; muerte arriba de unos 35 °C
    ciano_fotosintesis: float = 0.0022  # reserva de carbono por tick con luz plena
    ciano_ik: float = 0.35           # luz de media saturación (relativa a la del agua de 2 cm)
    ciano_respiracion: float = 0.00018  # reserva por tick, a 20 °C
    ciano_umbral_fijar: float = 0.1  # mg N/L de amonio + nitrato: por debajo forman heterocistos
    ciano_costo_fijar: float = 2.5   # fijar N2 cuesta más carbono (16 ATP por N2) y crece más lento
    ciano_velocidad: float = 0.03    # celdas por tick: se deslizan y flotan, no nadan
    ciano_acineto_por_dia: float = 0.6  # tasa de formar un acineto con frío, oscuridad o hambre
    ciano_lisis_dia: float = 0.015   # muerte por virus (cianófagos), natural
    ciano_division: float = 2.0      # el filamento se parte (hormogonio) al duplicar su tamaño

    # --- Microcystis aeruginosa (Río de la Plata), en una bahía --------------------------
    # Colonias en mucílago, sin heterocistos (no fijan N2: dependen del nitrógeno del agua), que
    # flotan con vesículas de gas y con calma se juntan en la superficie de la orilla (espuma).
    # Producen microcistina, una toxina del hígado que sale al agua cuando las células mueren.
    micro_mu_dia: float = 0.5        # 0,3–0,6 por día a 25 °C (Reynolds 2006)
    micro_t_optima: float = 30.0     # crecen mejor arriba de 25 °C (Paerl y Huisman 2008)
    micro_deriva: float = 0.015      # celdas por tick de día: la brisa empuja la espuma a la costa
    toxina_por_cuerpo_ug: float = 1.5  # microcistina dentro de una colonia de tamaño 1 (µg), a escala
    toxina_fuga_dia: float = 0.02    # lo que sale de células vivas (casi toda es intracelular)
    toxina_degradacion_dia: float = 0.14  # vida media de unos 5 días por bacterias (Jones y Orr 1994)
    toxina_riesgo_ug: float = 24.0   # guía de la OMS para bañarse (2020)
    toxina_colapso_ug: float = 100.0

    # --- Hidra verde (Hydra viridissima) y Chlorella, en agua dulce -------------------
    # El mundo de la colonia fija: pólipos de agua dulce de ~1 cm, carnívoros, pegados al
    # fondo por el disco basal; se mueven despacio (se deslizan o dan volteretas). Llevan
    # algas Chlorella dentro de sus células (simbionte de la cepa A99, cercana a C. variabilis)
    # que con luz les pasan maltosa; a cambio, el alga depende del nitrógeno de la hidra
    # (glutamina): afuera no crece (Hamada y otros 2018, eLife). Comen nauplios de Artemia, que
    # en agua dulce mueren a las 2–3 horas (FAO 1996, Manual on the production of live food).
    # Solo se usa con config_de_mundo("fijo"): Config(reproduccion=False) sigue siendo la colonia
    # fija de pulgas de antes.
    hidra: bool = False
    hidra_velocidad: float = 0.004   # celdas por tick: unos 2 mm por hora, casi quieta
    # Gasta mucho menos que una pulga de agua: aguanta ayunos de 10 a 20 días; algunas se deshacen
    # después de los 15 (Bossert y Slobodkin, informe NASA N83-31281). Con 0,15 del gasto de una
    # pulga, la reserva le dura unas dos semanas a oscuras.
    hidra_metabolismo: float = 0.15
    hidra_foto: float = 0.5          # parte del gasto en reposo que pagan las algas con luz plena (supuesto)
    presa_vida_h: float = 2.5        # vida media de los nauplios de Artemia en agua dulce

    # --- Colonia -------------------------------------------------------------------------
    mundo: str = "pulgas"            # "fijo" (sin reproducción), "pulgas" (Daphnia), "cianobacterias" o "microcystis"
    num_criaturas: int = 4           # de 1 a 6, misma especie, cada una con su estado oculto
    variacion_individual: float = 0.08  # desvío de cada rasgo (velocidad, apetito, metabolismo)
    radio_amontonamiento: float = 1.5   # celdas: más cerca que esto, se molestan despiertas
    estres_amontonamiento: float = 0.0015  # estrés por tick por cada vecina despierta cerca
    evitar_amontonamiento: float = 0.15    # prob. por tick de alejarse si está amontonada

    # --- Registro de conducta observable ------------------------------------------------
    historial_conducta_ticks: int = 3 * TICKS_POR_DIA

    def __post_init__(self):
        self.ideal_sal = self.sal_isosmotica / self.sal_escala
        if not 1 <= self.num_criaturas <= 6:
            raise ValueError("la colonia va de 1 a 6 criaturas")
        if self.mundo not in MUNDOS:
            raise ValueError(f"mundo desconocido: {self.mundo} (opciones: {', '.join(MUNDOS)})")
        # El mundo y la reproducción van juntos: sin reproducción es el mundo fijo.
        if self.mundo == "fijo":
            self.reproduccion = False
        elif not self.reproduccion:
            self.mundo = "fijo"


# Los tres mundos que se pueden elegir, con su nombre en pantalla.
MUNDOS = {
    "fijo": "hidra verde y Chlorella",
    "pulgas": "pulgas de agua",
    "cianobacterias": "cianobacterias",
    "microcystis": "Microcystis en la bahía",
}

# Nombre científico de lo que vive en cada mundo (el título del visor).
ESPECIES = {
    "fijo": "Hydra viridissima · Chlorella vulgaris · C. sorokiniana",
    "pulgas": "Daphnia magna",
    "cianobacterias": "Nodularia spumigena",
    "microcystis": "Microcystis aeruginosa",
}


# Algas libres del mundo de la hidra: dos especies de Chlorella, con su modelo de temperaturas
# cardinales (Rosso 1993) y los valores de la recopilación de Rossi y otros (2023, tabla 3):
# temperatura mínima, óptima y máxima (°C), y el crecimiento máximo por día (1,7–2 para las dos).
CHLORELLAS = (
    {"clave": "vulgaris", "nombre": "Chlorella vulgaris", "tmin": 2.2, "topt": 28.9, "tmax": 42.8, "mu_dia": 1.8},
    {"clave": "sorokiniana", "nombre": "Chlorella sorokiniana", "tmin": 12.5, "topt": 36.6, "tmax": 44.4, "mu_dia": 1.8},
)

# Lo que cambia en el mundo de la hidra: agua dulce, presas en vez de algas como comida.
_HIDRA = {
    "hidra": True,
    "sal_agua_nueva": 0.2,           # agua dulce (agua de canilla sin cloro o de estanque)
    "sal_escala": 5.0,               # una hidra de agua dulce sufre con poca sal: ~1,5 g/kg ya es extremo
    "sal_isosmotica": 0.2,
    # Sin presas en el agua es lo normal (se alimenta 2 o 3 veces por semana); de más, se pudren.
    "zona_comida": Zona((-1.0, 0.5), (-1.0, 1.01)),
    "zona_sal": Zona((0.0, 1.0), (-1.0, 2.0)),
}


def config_de_mundo(mundo: str, **kw) -> "Config":
    """La configuración de uno de los cuatro mundos."""
    if mundo == "fijo":
        kw = {**_HIDRA, **kw}
    return Config(mundo=mundo, reproduccion=mundo != "fijo", **kw)


def completar_config(cfg: Config) -> Config:
    """Completa una configuración guardada con una versión anterior: lo que le falta toma el
    valor por defecto, y un mundo de antes de la reproducción sigue con su colonia fija."""
    if not hasattr(cfg, "reproduccion"):
        cfg.reproduccion = False
    if not hasattr(cfg, "mundo"):
        cfg.mundo = "pulgas" if cfg.reproduccion else "fijo"
    for k, v in vars(Config(reproduccion=False)).items():
        if not hasattr(cfg, k):
            setattr(cfg, k, v)
    return cfg
