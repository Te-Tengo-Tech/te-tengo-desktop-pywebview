"""Thresholds of the kinematic classification.

The agent reads them from the ``[clasificacion]`` table of its installation file. The origin
of each value is given in the thresholds table of ``docs/classification-spec.md``.
"""

from pydantic import BaseModel, Field


class Umbrales(BaseModel):
    model_config = {"frozen": True}

    velocidad_descenso_min: float | None = Field(
        default=None,
        gt=0,
        description=(
            "R1. Velocidad mínima de bajada del centro de la cadera, en cuerpos por segundo. "
            "Sin valor por defecto: se calibra con pruebas. Mientras falte, el servicio arranca "
            "pero no acepta video."
        ),
    )

    angulo_linea_central_max_grados: float = Field(
        default=45.0,
        gt=0,
        lt=90,
        description="R2. Por debajo de este ángulo con el suelo, el cuerpo perdió la vertical.",
    )
    razon_ancho_alto_min: float = Field(
        default=1.0,
        gt=0,
        description="R3. Desde esta razón ancho/alto, el cuerpo está más acostado que de pie.",
    )
    intervalo_velocidad_s: float = Field(
        default=0.25,
        gt=0,
        description="R1. Separación mínima entre las dos muestras con que se mide la velocidad.",
    )
    ventana_velocidad_s: float = Field(
        default=1.0,
        gt=0,
        description="R1. Hasta cuánto atrás se busca la muestra para medir la bajada (A3).",
    )
    persistencia_erguido_s: float = Field(
        default=1.0,
        ge=0,
        description="R5. Tiempo que la persona debe verse erguida para declarar la recuperación.",
    )
    ventana_reaccion_s: float = Field(
        default=1.48,
        gt=0,
        description=(
            "R4 y R7. Tiempo máximo entre el inicio de la caída y la postura horizontal; si en "
            "ese tiempo la persona vuelve a estar erguida, fue un movimiento inestable."
        ),
    )
    confirmacion_suelo_s: float = Field(
        default=30.0,
        gt=0,
        description="R6. Tiempo en el suelo que confirma la caída.",
    )
    descenso_caida_lenta_min: float = Field(
        default=0.4,
        gt=0,
        description=(
            "R9. Bajada mínima de la cadera desde la última vez que se vio a la persona erguida, "
            "en largos de la línea central, para considerar una caída lenta."
        ),
    )
    ventana_caida_lenta_s: float = Field(
        default=10.0,
        gt=0,
        description=(
            "R9. Tiempo máximo entre la última vez erguida y el inicio de la postura horizontal "
            "en una caída lenta."
        ),
    )
    permanencia_caida_lenta_s: float = Field(
        default=2.0,
        ge=0,
        description="R9. Tiempo que el cuerpo debe seguir horizontal y abajo en una caída lenta.",
    )
    angulo_inestable_max_grados: float = Field(
        default=60.0,
        gt=0,
        lt=90,
        description=(
            "R7b. Por debajo de este ángulo con el suelo, después de una bajada rápida de la "
            "cadera, el cuerpo se está tambaleando (más holgado que R2: un tropiezo casi nunca "
            "llega a 45°)."
        ),
    )
    velocidad_inestable_min: float = Field(
        default=0.2,
        gt=0,
        description="R7b. Bajada de la cadera, en cuerpos por segundo, que abre un tambaleo.",
    )
    persistencia_inestable_s: float = Field(
        default=0.4,
        ge=0,
        description=(
            "R7b. Tiempo mínimo que el cuerpo debe seguir inclinado para abrir el tambaleo "
            "(descarta un fotograma suelto mal estimado)."
        ),
    )
    ventana_inestable_s: float = Field(
        default=2.0,
        gt=0,
        description=(
            "R7b. Tiempo máximo entre que se abre el tambaleo y la persona vuelve a estar "
            "erguida; pasado ese tiempo es una postura deliberada (agacharse, recoger) y no avisa."
        ),
    )
    sin_deteccion_confiable_s: float = Field(
        default=300.0,
        gt=0,
        description="R8. Tiempo seguido sin ver a la persona antes de avisar.",
    )
    visibilidad_min: float = Field(
        default=0.5,
        ge=0,
        le=1,
        description="A5. Visibilidad mínima para usar un landmark en el rectángulo del cuerpo.",
    )

    @property
    def calibrado(self) -> bool:
        return self.velocidad_descenso_min is not None
