from pydantic import BaseModel, model_validator, field_validator
from datetime import date, datetime
from typing import Union, Optional


# ========= EMPRESA =========

class EmpresaCreate(BaseModel):
    nombre: str
    numero_contacto: str | None = None
    anios_informados: str | None = ""


class EmpresaOut(BaseModel):
    id: int
    nombre: str
    codigo_acceso: str
    numero_contacto: str | None = None
    anios_informados: str | None = ""

    class Config:
        from_attributes = True


# ========= GRUPO =========

class GrupoCreate(BaseModel):
    nombre: str
    empresa_id: int
    cantidad_estudiantes: int = 0
    cantidad_padres: int = 0
    cantidad_guias: int = 0

    fecha_entrada: date
    fecha_salida: date

    discos_compradas: int
    discos_opcionales: int = 0
    permite_alcohol: bool
    es_mix_grupo: bool = False  # Mix (pulsera): acepta grupos con y sin alcohol

    parque_acceso: bool = False
    parque_con_comida: bool = False

    campamento_acceso: bool = False
    campamento_con_comida: bool = False

    zacarias_acceso: bool = False
    zacarias_con_comida: bool = False
    zacarias_ultimo_dia: bool = False

    pool_acceso: bool
    pool_con_comida: bool
    cena_velas: bool = False
    bar_hielo: bool = False
    pagantes_finales: int | None = None
    pagantes_finales_disco: int | None = None
    pagantes_finales_parque: int | None = None
    pagantes_finales_campamento: int | None = None
    pagantes_finales_zacarias: int | None = None
    pagantes_finales_pool: int | None = None
    pagantes_finales_cena: int | None = None
    pagantes_finales_hielo: int | None = None
    pagantes_finales_combo: int | None = None

    surf_acceso: bool = False
    unipraias_acceso: bool = False
    beto_acceso: bool = False
    barco_acceso: bool = False
    cristo_acceso: bool = False
    sunset_acceso: bool = False
    quinta_comida_acceso: bool = False
    multiparque_acceso: bool = False
    parador_acceso: bool = False

    cantidad_celiacos: int | None = 0
    restricciones_alimentarias: str | None = None
    notas_quinta_comida: str | None = None
    contacto_grupo: str | None = None

    pagantes_finales_surf: int | None = None
    pagantes_finales_unipraias: int | None = None
    pagantes_finales_beto: int | None = None
    pagantes_finales_barco: int | None = None
    pagantes_finales_cristo: int | None = None
    pagantes_finales_sunset: int | None = None
    pagantes_finales_quinta_comida: int | None = None
    pagantes_finales_multiparque: int | None = None
    pagantes_finales_disco_opcional: int | None = None
    disco_opcional_estudiantes: int | None = None
    disco_opcional_padres: int | None = None
    disco_opcional_guias: int | None = None

    @model_validator(mode="after")
    def fecha_salida_posterior(self):
        if self.fecha_entrada and self.fecha_salida:
            if self.fecha_salida <= self.fecha_entrada:
                raise ValueError("La fecha de salida debe ser posterior a la fecha de entrada.")
        return self


class GrupoUpdate(GrupoCreate):
    pass


class GrupoPagantesUpdate(BaseModel):
    pagantes_finales: int | None = None
    servicio: str | None = None


# ========= TEMATICA =========

class TematicaCreate(BaseModel):
    nombre: str
    descripcion: str = ""


class TematicaOut(BaseModel):
    id: int
    nombre: str
    descripcion: str

    class Config:
        from_attributes = True


# ========= EVENTO =========

class EventoCreate(BaseModel):
    nombre: str
    tipo: str
    capacidad_maxima: int
    complejo: Union[str, None] = None
    ubicacion: Union[str, None] = None
    maps_url: Union[str, None] = None

class EventoUpdate(BaseModel):
    nombre: Union[str, None] = None
    capacidad_maxima: int
    complejo: Union[str, None] = None
    ubicacion: Union[str, None] = None
    maps_url: Union[str, None] = None


# ⭐ FIX 422 DEFINITIVO
class FechaEventoCreate(BaseModel):
    evento_id: int
    fecha: date  # solo date, Pydantic convertirá "YYYY-MM-DD"
    horario: Union[str, None] = None
    con_alcohol: bool = False
    es_mix_evento: bool = False  # Mix (pulsera)
    tematica_id: Union[int, None] = None  # opcional, solo para discos
    show: Union[str, None] = None          # notas internas admin/equipo
    animador: Union[str, None] = None      # notas internas admin/equipo
    cantidad_cajas: Union[int, None] = None
    cantidad_seguridad: Union[int, None] = None
    cantidad_limpieza: Union[int, None] = None
    cantidad_ambulancias: Union[int, None] = None
    es_privado: bool = False
    empresa_privada_id: Union[int, None] = None


# ========= ASIGNACION =========

class AsignacionCreate(BaseModel):
    grupo_id: int
    fecha_evento_id: int


# ========= FINANZAS =========

class FinanzasEmpresaCreate(BaseModel):
    empresa_id: int
    moneda: str = "ARS"
    tasa_cambio: float = 5.3
    servicios_monedas: Optional[str] = "{}"
    moneda_liquidacion: Optional[str] = "USD"
    precio_disco_individual: float = 0
    precio_disco_opcional: float = 0
    precio_parque_individual: float = 0
    precio_parque_con_comida: float = 0
    precio_parque_sin_comida: float = 0
    
    precio_campamento_individual: float = 0
    precio_campamento_con_comida: float = 0
    precio_campamento_sin_comida: float = 0

    precio_zacarias_individual: float = 0
    precio_zacarias_con_comida: float = 0
    precio_zacarias_sin_comida: float = 0

    precio_pool_individual: float = 0
    precio_pool_con_comida: float = 0
    precio_pool_sin_comida: float = 0
    precio_cena_velas: float = 0
    precio_bar_hielo: float = 0

    # Almuerzos y Cenas (Venta de Comidas en Restaurantes)
    precio_almuerzo: float = 0
    precio_cena: float = 0

    es_combo: bool = False
    precio_combo: float = 0
    combo_discos: int = 0
    combo_parque: bool = False
    combo_campamento: bool = False
    combo_zacarias: bool = False
    combo_pool: bool = False
    combo_cena_velas: bool = False
    combo_bar_hielo: bool = False
    
    precio_surf: float = 0
    precio_unipraias: float = 0
    precio_beto: float = 0
    precio_barco: float = 0
    precio_cristo: float = 0
    precio_sunset: float = 0
    precio_quinta_comida: float = 0
    precio_multiparque: float = 0

    combo_surf: bool = False
    combo_unipraias: bool = False
    combo_beto: bool = False
    combo_barco: bool = False
    combo_cristo: bool = False
    combo_sunset: bool = False
    combo_quinta_comida: bool = False
    combo_multiparque: bool = False
    
    disco_liberados_ratio: int = 0
    disco_padres_gratis: bool = False
    disco_guias_gratis: bool = False
    parque_liberados_ratio: int = 0
    parque_padres_gratis: bool = False
    parque_guias_gratis: bool = False
    
    campamento_liberados_ratio: int = 0
    campamento_padres_gratis: bool = False
    campamento_guias_gratis: bool = False

    zacarias_liberados_ratio: int = 0
    zacarias_padres_gratis: bool = False
    zacarias_guias_gratis: bool = False

    pool_liberados_ratio: int = 0
    pool_padres_gratis: bool = False
    pool_guias_gratis: bool = False

class PrecioServicioMensualCreate(BaseModel):
    servicio: str
    mes: int
    precio: float
    moneda: Optional[str] = "USD"

class PrecioServicioMensualOut(PrecioServicioMensualCreate):
    id: int
    class Config:
        from_attributes = True

class FinanzasEmpresaOut(FinanzasEmpresaCreate):
    id: int
    precios_mensuales: list[PrecioServicioMensualOut] = []
    class Config:
        from_attributes = True

class PagoCreate(BaseModel):
    empresa_id: int
    monto: float
    fecha: date
    metodo: str
    nota: Union[str, None] = None
    moneda: Optional[str] = "USD"
    tasa_cambio: Optional[float] = 5.3
    monto_convertido: Optional[float] = None

class PagoUpdate(BaseModel):
    monto: Optional[float] = None
    fecha: Optional[date] = None
    metodo: Optional[str] = None
    nota: Optional[str] = None
    moneda: Optional[str] = None
    tasa_cambio: Optional[float] = None
    monto_convertido: Optional[float] = None

class PagoOut(PagoCreate):
    id: int
    class Config:
        from_attributes = True


# ========= PROVEEDOR =========

class ProveedorCreate(BaseModel):
    nombre: str
    data: Union[str, None] = None

class ProveedorOut(BaseModel):
    id: int
    nombre: str
    data: str

    class Config:
        from_attributes = True


# ========= HOTELERIA =========

class HotelCreate(BaseModel):
    nombre: str

class HotelOut(BaseModel):
    id: int
    nombre: str

    class Config:
        from_attributes = True

class ReservaHotelCreate(BaseModel):
    empresa_id: int
    hotel_id: int
    fecha_ingreso: date
    fecha_salida: date

    total_habitaciones: int = 0
    cant_single: int = 0
    cant_doble: int = 0
    cant_triple: int = 0
    cant_cuadruple: int = 0
    cant_quintuple: int = 0

    tarifa_single: float = 0
    tarifa_doble: float = 0
    tarifa_triple: float = 0
    tarifa_cuadruple: float = 0
    tarifa_quintuple: float = 0

    @model_validator(mode="after")
    def fecha_salida_posterior(self):
        if self.fecha_ingreso and self.fecha_salida:
            if self.fecha_salida <= self.fecha_ingreso:
                raise ValueError("La fecha de salida debe ser posterior a la fecha de ingreso.")
        return self

class ReservaHotelOut(ReservaHotelCreate):
    id: int

    class Config:
        from_attributes = True

class ReservaHotelWithRelations(ReservaHotelOut):
    empresa: EmpresaOut
    hotel: HotelOut

class PagoHotelCreate(BaseModel):
    empresa_id: int
    hotel_id: int
    reserva_id: Union[int, None] = None
    monto: float
    fecha: date
    metodo: str
    nota: Union[str, None] = None

class PagoHotelOut(PagoHotelCreate):
    id: int

    class Config:
        from_attributes = True


# ========= GASTOS EMPRESA =========

class GastoCreate(BaseModel):
    fecha: date | None = None
    concepto: str
    categoria: str | None = None
    total_reales: float | None = None
    total_dolares: float | None = None
    origen_usd: str | None = None
    observaciones: str | None = None


class GastoUpdate(BaseModel):
    fecha: date | None = None
    concepto: str | None = None
    categoria: str | None = None
    total_reales: float | None = None
    total_dolares: float | None = None
    origen_usd: str | None = None
    observaciones: str | None = None


class GastoOut(BaseModel):
    id: int
    fecha: date | None = None
    concepto: str
    categoria: str | None = None
    total_reales: float | None = None
    total_dolares: float | None = None
    origen_usd: str | None = None
    observaciones: str | None = None

    class Config:
        from_attributes = True


class GastoBulkCreate(BaseModel):
    gastos: list[GastoCreate]


# ========= LINK PERSONALIZADO =========

class LinkPersonalizadoCreate(BaseModel):
    empresa_id: int | None = None
    empresas_ids: list[int] | None = None
    todas_las_empresas: bool = False
    nombre: str
    servicios_permitidos: list[str]
    eventos_permitidos: list[int] | None = None
    grupos_permitidos: list[int] | None = None
    incluir_vouchers: bool = False


class LinkPersonalizadoUpdate(BaseModel):
    nombre: str | None = None
    empresa_id: int | None = None
    empresas_ids: list[int] | None = None
    todas_las_empresas: bool | None = None
    servicios_permitidos: list[str] | None = None
    eventos_permitidos: list[int] | None = None
    grupos_permitidos: list[int] | None = None
    incluir_vouchers: bool | None = None
    activo: bool | None = None


class LinkPersonalizadoOut(BaseModel):
    id: int
    token: str
    empresa_id: int | None = None
    empresa_nombre: str | None = None
    empresas_ids: list[int] | None = None
    todas_las_empresas: bool = False
    empresas_nombres: list[str] = []
    nombre: str
    servicios_permitidos: list[str]
    eventos_permitidos: list[int] | None = None
    grupos_permitidos: list[int] | None = None
    incluir_vouchers: bool
    activo: bool
    creado_en: str | None = None

    class Config:
        from_attributes = True


# ========= ANOTACIONES GRUPO =========

class HotelSegmentoCreate(BaseModel):
    hotel_nombre: str
    cant_pax: int | None = None
    fecha_ingreso: date | None = None
    fecha_salida: date | None = None
    notas: str | None = None


class HotelSegmentoOut(HotelSegmentoCreate):
    id: int

    class Config:
        from_attributes = True


class ComidaGrupoCreate(BaseModel):
    fecha: date
    tipo_comida: str  # almuerzo | cena | desayuno
    lugar: str | None = None
    ubicacion: str | None = None
    maps_url: str | None = None
    cant_pax: int | None = None
    precio_unitario: float | None = None
    hora: str | None = None
    notas: str | None = None

    @field_validator("precio_unitario", mode="before")
    @classmethod
    def parse_precio(cls, v):
        if v == "" or v is None:
            return None
        if isinstance(v, str):
            v = v.replace(",", ".").strip()
            return float(v) if v else None
        return float(v)

    @field_validator("cant_pax", mode="before")
    @classmethod
    def parse_cant_pax(cls, v):
        if v == "" or v is None:
            return None
        return int(v)


class ComidaGrupoOut(ComidaGrupoCreate):
    id: int
    token: str | None = None
    usado: bool = False
    fecha_uso: str | None = None
    subtotal: float | None = None

    class Config:
        from_attributes = True


class AnotacionGrupoUpdate(BaseModel):
    cant_hombres: int | None = None
    cant_mujeres: int | None = None
    cant_tripulacion: int | None = None
    notas_generales: str | None = None


class AnotacionGrupoOut(BaseModel):
    id: int
    grupo_id: int
    cant_hombres: int | None = None
    cant_mujeres: int | None = None
    cant_tripulacion: int | None = None
    notas_generales: str | None = None
    actualizado_en: str | None = None
    hoteles: list[HotelSegmentoOut] = []
    comidas: list[ComidaGrupoOut] = []
    # Campos extra enriquecidos en el router (no vienen de BD directamente)
    grupo_nombre: str | None = None
    empresa_nombre: str | None = None
    fecha_entrada: date | None = None
    fecha_salida: date | None = None
    cantidad_pax: int | None = None
    cantidad_estudiantes: int | None = None
    cantidad_padres: int | None = None
    cantidad_guias: int | None = None

    class Config:
        from_attributes = True


# ========= ASISTENCIA REAL (PLANILLA NOCTURNA) =========

class AsistenciaRealCreate(BaseModel):
    fecha_evento_id: int
    empresa_id: int | None = None
    grupo_id: int | None = None
    empresa_nombre_raw: str | None = None
    estudiantes_reales: int = 0
    padres_reales: int = 0
    staff_reales: int = 0
    total_real: int | None = None
    firmado_por: str | None = None
    observaciones: str | None = None
    origen: str = "MANUAL"


class AsistenciaRealUpdate(BaseModel):
    empresa_id: int | None = None
    grupo_id: int | None = None
    empresa_nombre_raw: str | None = None
    estudiantes_reales: int | None = None
    padres_reales: int | None = None
    staff_reales: int | None = None
    total_real: int | None = None
    firmado_por: str | None = None
    observaciones: str | None = None


# ========= QUINTA COMIDA (PROVEEDORES) =========

class LinkQuintaComidaUpdate(BaseModel):
    nombre: str | None = None
    activo: bool | None = None


class LinkQuintaComidaOut(BaseModel):
    id: int
    token: str
    nombre: str
    activo: bool
    creado_en: str | None = None
    actualizado_en: str | None = None

    class Config:
        from_attributes = True


class QuintaComidaGrupoUpdate(BaseModel):
    cantidad_celiacos: int | None = None
    restricciones_alimentarias: str | None = None
    notas_quinta_comida: str | None = None
    contacto_grupo: str | None = None
    pagantes_finales_quinta_comida: int | None = None
    empresa_numero_contacto: str | None = None
