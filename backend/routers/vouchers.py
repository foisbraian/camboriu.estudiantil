import os
import tempfile
import textwrap

from fastapi import APIRouter, Depends, HTTPException, Response, BackgroundTasks
from fastapi.responses import JSONResponse, FileResponse
from sqlalchemy.orm import Session
from sqlalchemy import func
from database import get_db
import models
import secrets
import qrcode
import io
from datetime import datetime, date, time, timedelta
from zoneinfo import ZoneInfo
from typing import Optional
from collections import defaultdict
from PIL import Image, ImageDraw, ImageFont
from openpyxl import Workbook

router = APIRouter(prefix="/vouchers", tags=["Vouchers"])
BALNEARIO_TZ = ZoneInfo("America/Sao_Paulo")

WINDOW_CONFIG = {
    "DISCO": {"start": time(22, 0), "end": time(6, 0), "offset_days": 1},
    "PARQUE": {"start": time(8, 0), "end": time(18, 0), "offset_days": 0},
    "CAMPAMENTO": {"start": time(8, 0), "end": time(18, 0), "offset_days": 0},
    "ZACARIAS": {"start": time(8, 0), "end": time(18, 0), "offset_days": 0},
    "BIENVENIDA": {"start": time(9, 0), "end": time(21, 0), "offset_days": 0},
    "POOL": {"start": time(10, 0), "end": time(18, 0), "offset_days": 0},
    "CENA": {"start": time(20, 0), "end": time(23, 30), "offset_days": 0},
}


def _cleanup_file(path: str):
    try:
        os.remove(path)
    except OSError:
        pass


def build_event_window(fecha_evento: models.FechaEvento):
    config = WINDOW_CONFIG.get((fecha_evento.evento.tipo or "").upper(), None)
    if not config:
        config = {"start": time(0, 0), "end": time(23, 59), "offset_days": 0}

    inicio_dt = datetime.combine(fecha_evento.fecha, config["start"], tzinfo=BALNEARIO_TZ)
    fin_dt = datetime.combine(
        fecha_evento.fecha + timedelta(days=config["offset_days"]),
        config["end"],
        tzinfo=BALNEARIO_TZ
    )
    etiqueta = f"{inicio_dt.strftime('%d/%m %H:%M')} - {fin_dt.strftime('%d/%m %H:%M')} {inicio_dt.tzname()}"
    return inicio_dt, fin_dt, etiqueta


@router.get("/agenda")
def listar_eventos_para_validacion(
    fecha: Optional[date] = None,
    db: Session = Depends(get_db)
):
    referencia = fecha or datetime.now(BALNEARIO_TZ).date()
    ventana_inicio = referencia - timedelta(days=1)
    ventana_fin = referencia + timedelta(days=1)

    dia_inicio = datetime.combine(referencia, time.min, tzinfo=BALNEARIO_TZ)
    dia_fin = dia_inicio + timedelta(days=1)

    fechas_evento = (
        db.query(models.FechaEvento)
        .join(models.Evento)
        .filter(models.FechaEvento.fecha >= ventana_inicio)
        .filter(models.FechaEvento.fecha <= ventana_fin)
        .order_by(models.FechaEvento.fecha, models.Evento.tipo)
        .all()
    )

    respuesta = []
    for f in fechas_evento:
        inicio_dt, fin_dt, etiqueta = build_event_window(f)
        if fin_dt <= dia_inicio or inicio_dt >= dia_fin:
            continue
        respuesta.append({
            "fecha_evento_id": f.id,
            "fecha": str(f.fecha),
            "evento": {
                "id": f.evento.id,
                "nombre": f.evento.nombre,
                "tipo": f.evento.tipo
            },
            "tematica": f.tematica.nombre if f.tematica else None,
            "con_alcohol": f.con_alcohol,
            "ventana": {
                "inicio": inicio_dt.isoformat(),
                "fin": fin_dt.isoformat(),
                "label": etiqueta
            }
        })

    return respuesta

def generate_unique_token(db: Optional[Session] = None):
    while True:
        token = secrets.token_urlsafe(16)
        if not db:
            return token
        exists = db.query(models.Voucher.id).filter(models.Voucher.token == token).first()
        if not exists:
            return token


def obtener_pax_voucher(asignacion: models.Asignacion) -> int:
    """Retorna la cantidad exacta de PAX que corresponde a este voucher.
    Si la asignación tiene desglose explícito o pax_asignados explícitos (ej: opcional vendido),
    retorna esa cantidad. Si no, busca el desglose o pagantes_finales del grupo para ese servicio.
    Por defecto retorna grupo.cantidad_pax.
    """
    a_est = getattr(asignacion, "estudiantes_asignados", None)
    a_pdr = getattr(asignacion, "padres_asignados", None)
    a_gui = getattr(asignacion, "guias_asignados", None)
    if a_est is not None or a_pdr is not None or a_gui is not None:
        return max(0, int(a_est or 0)) + max(0, int(a_pdr or 0)) + max(0, int(a_gui or 0))

    if asignacion.pax_asignados and asignacion.pax_asignados > 0:
        return asignacion.pax_asignados

    grupo = asignacion.grupo
    if not grupo:
        return 0

    if getattr(asignacion, "es_opcional", False):
        tipo = ""
        if asignacion.fecha_evento and asignacion.fecha_evento.evento:
            tipo = (asignacion.fecha_evento.evento.tipo or "").upper()

        if tipo == "DISCO":
            g_est = getattr(grupo, "disco_opcional_estudiantes", None)
            g_pdr = getattr(grupo, "disco_opcional_padres", None)
            g_gui = getattr(grupo, "disco_opcional_guias", None)
            if g_est is not None or g_pdr is not None or g_gui is not None:
                return max(0, int(g_est or 0)) + max(0, int(g_pdr or 0)) + max(0, int(g_gui or 0))

        TIPO_A_CAMPO_PAX = {
            "HIELO":         "pagantes_finales_hielo",
            "CENA":          "pagantes_finales_cena",
            "POOL":          "pagantes_finales_pool",
            "ZACARIAS":      "pagantes_finales_zacarias",
            "PARQUE":        "pagantes_finales_parque",
            "CAMPAMENTO":    "pagantes_finales_campamento",
            "SURF":          "pagantes_finales_surf",
            "UNIPRAIAS":     "pagantes_finales_unipraias",
            "BETO":          "pagantes_finales_beto",
            "BARCO":         "pagantes_finales_barco",
            "CRISTO":        "pagantes_finales_cristo",
            "SUNSET":        "pagantes_finales_sunset",
            "QUINTA_COMIDA": "pagantes_finales_quinta_comida",
            "MULTIPARQUE":   "pagantes_finales_multiparque",
            "DISCO":         "pagantes_finales_disco_opcional",
        }
        campo = TIPO_A_CAMPO_PAX.get(tipo)
        if campo:
            val = getattr(grupo, campo, None)
            if val is not None and val > 0:
                return val

    return grupo.cantidad_pax or 0


def obtener_desglose_asignacion(asignacion: models.Asignacion) -> tuple[int, int, int]:
    """Retorna (estudiantes/pax, padres, staff) para una asignación."""
    es_opc = bool(getattr(asignacion, "es_opcional", False))
    if es_opc:
        a_est = getattr(asignacion, "estudiantes_asignados", None)
        a_pdr = getattr(asignacion, "padres_asignados", None)
        a_gui = getattr(asignacion, "guias_asignados", None)
        if a_est is not None or a_pdr is not None or a_gui is not None:
            return (
                max(0, int(a_est or 0)),
                max(0, int(a_pdr or 0)),
                max(0, int(a_gui or 0)),
            )
        if asignacion.pax_asignados and asignacion.pax_asignados > 0:
            return (int(asignacion.pax_asignados), 0, 0)
        grupo = asignacion.grupo
        tipo = ""
        if asignacion.fecha_evento and asignacion.fecha_evento.evento:
            tipo = (asignacion.fecha_evento.evento.tipo or "").upper()
        if tipo == "DISCO" and grupo:
            g_est = getattr(grupo, "disco_opcional_estudiantes", None)
            g_pdr = getattr(grupo, "disco_opcional_padres", None)
            g_gui = getattr(grupo, "disco_opcional_guias", None)
            if g_est is not None or g_pdr is not None or g_gui is not None:
                return (
                    max(0, int(g_est or 0)),
                    max(0, int(g_pdr or 0)),
                    max(0, int(g_gui or 0)),
                )
            if getattr(grupo, "pagantes_finales_disco_opcional", None):
                return (int(grupo.pagantes_finales_disco_opcional), 0, 0)
            return (
                grupo.cantidad_estudiantes or 0,
                grupo.cantidad_padres or 0,
                grupo.cantidad_guias or 0,
            )
        return (obtener_pax_voucher(asignacion), 0, 0)
    grupo = asignacion.grupo
    if not grupo:
        return (0, 0, 0)
    return (
        grupo.cantidad_estudiantes or 0,
        grupo.cantidad_padres or 0,
        grupo.cantidad_guias or 0,
    )


def obtener_comida_label(grupo: models.Grupo, evento: models.Evento) -> Optional[str]:
    tipo_upper = (evento.tipo or "").upper()
    nombre_lower = (evento.nombre or "").lower()
    if tipo_upper == "PARQUE":
        return "Con comida" if grupo.parque_con_comida else "Sin comida"
    if tipo_upper == "CAMPAMENTO":
        return "Con comida" if getattr(grupo, "campamento_con_comida", False) else "Sin comida"
    if tipo_upper == "ZACARIAS":
        return "Con comida" if getattr(grupo, "zacarias_con_comida", False) else "Sin comida"
    if tipo_upper in {"POOL", "CASCATA"} or "cascata" in nombre_lower:
        return "Con comida" if grupo.pool_con_comida else "Sin comida"
    return None


def construir_resumen_asignaciones(
    asignaciones: list[models.Asignacion],
    fecha_evento: models.FechaEvento,
    empresa: models.Empresa,
    db: Session,
) -> dict:
    """Agrega múltiples asignaciones de una empresa a un mismo FechaEvento en un resumen unificado."""
    evento = fecha_evento.evento
    grupo_ids = list({a.grupo_id for a in asignaciones if a.grupo_id})

    notas_por_grupo = {}
    if grupo_ids:
        anotaciones = (
            db.query(models.AnotacionGrupo)
            .filter(models.AnotacionGrupo.grupo_id.in_(grupo_ids))
            .all()
        )
        for an in anotaciones:
            if an.notas_generales and an.notas_generales.strip():
                notas_por_grupo[an.grupo_id] = an.notas_generales.strip()

    horario_emp = (
        db.query(models.HorarioEmpresa)
        .filter(
            models.HorarioEmpresa.empresa_id == empresa.id,
            models.HorarioEmpresa.fecha_evento_id == fecha_evento.id,
        )
        .first()
    )
    horario_val = (
        horario_emp.horario
        if horario_emp and horario_emp.horario
        else getattr(fecha_evento, "horario", None)
    )
    horario_nota = horario_emp.nota if horario_emp and horario_emp.nota else None

    vistos: dict[tuple[int, bool], dict] = {}
    for asig in asignaciones:
        grupo = asig.grupo
        if not grupo:
            continue
        es_opc = bool(getattr(asig, "es_opcional", False))
        key = (grupo.id, es_opc)
        if key in vistos:
            vistos[key]["turnos"] += 1
            continue

        est, padres, staff = obtener_desglose_asignacion(asig)
        comida_lbl = obtener_comida_label(grupo, evento)
        vistos[key] = {
            "grupo_id": grupo.id,
            "nombre": grupo.nombre,
            "pax": est,
            "padres": padres,
            "staff": staff,
            "comida": comida_lbl,
            "es_opcional": es_opc,
            "notas": notas_por_grupo.get(grupo.id),
            "turnos": 1,
        }

    grupos_detalle = sorted(vistos.values(), key=lambda g: (g["nombre"] or "").lower())

    total_est = sum(g["pax"] for g in grupos_detalle)
    total_padres = sum(g["padres"] for g in grupos_detalle)
    total_staff = sum(g["staff"] for g in grupos_detalle)
    all_opcional = bool(grupos_detalle) and all(g["es_opcional"] for g in grupos_detalle)
    any_opcional = any(g["es_opcional"] for g in grupos_detalle)

    comidas_unicas = {g["comida"] for g in grupos_detalle if g["comida"]}
    if len(comidas_unicas) == 1:
        comida_resumen = next(iter(comidas_unicas))
    elif len(comidas_unicas) > 1:
        comida_resumen = "Mixto (ver detalle)"
    else:
        comida_resumen = None

    tematica_nombre = fecha_evento.tematica.nombre if fecha_evento.tematica else None
    tematica_desc = (
        fecha_evento.tematica.descripcion.strip()
        if fecha_evento.tematica and fecha_evento.tematica.descripcion
        else None
    )
    complejo_val = getattr(evento, "complejo", None)
    ubicacion_val = getattr(evento, "ubicacion", None)
    maps_url_val = getattr(evento, "maps_url", None)

    if tematica_nombre and tematica_desc:
        descripcion = f"{tematica_nombre} ({tematica_desc})"
    elif tematica_nombre:
        descripcion = tematica_nombre
    else:
        descripcion = None

    grupo_label = ", ".join(g["nombre"] for g in grupos_detalle)

    return {
        "total_estudiantes": total_est,
        "total_padres": total_padres,
        "total_staff": total_staff,
        "grupos_detalle": grupos_detalle,
        "grupo_label": grupo_label,
        "comida": comida_resumen,
        "horario": horario_val,
        "horario_nota": horario_nota,
        "tematica": tematica_nombre,
        "tematica_descripcion": tematica_desc,
        "complejo": complejo_val,
        "ubicacion": ubicacion_val,
        "maps_url": maps_url_val,
        "es_opcional": all_opcional,
        "descripcion": descripcion,
    }


def get_or_create_parent_voucher(empresa_id: int, fecha_evento_id: int, db: Session) -> models.Voucher:
    voucher = (
        db.query(models.Voucher)
        .filter(
            models.Voucher.empresa_id == empresa_id,
            models.Voucher.fecha_evento_id == fecha_evento_id,
            models.Voucher.asignacion_id.is_(None),
            models.Voucher.usado == False,
        )
        .first()
    )
    if not voucher:
        voucher = models.Voucher(
            token=generate_unique_token(db),
            empresa_id=empresa_id,
            fecha_evento_id=fecha_evento_id,
            asignacion_id=None,
            usado=False,
        )
        db.add(voucher)
        db.commit()
        db.refresh(voucher)
    return voucher


def get_or_create_single_voucher(asignacion_id: int, db: Session) -> models.Voucher:
    voucher = (
        db.query(models.Voucher)
        .filter(models.Voucher.asignacion_id == asignacion_id, models.Voucher.usado == False)
        .first()
    )
    if not voucher:
        voucher = (
            db.query(models.Voucher)
            .filter(models.Voucher.asignacion_id == asignacion_id)
            .order_by(models.Voucher.id.desc())
            .first()
        )
    if not voucher:
        voucher = models.Voucher(
            token=generate_unique_token(db),
            asignacion_id=asignacion_id,
            usado=False,
        )
        db.add(voucher)
        db.commit()
        db.refresh(voucher)
    return voucher


def _pasaron_dos_dias(
    fecha_val,
    fecha_uso_val: Optional[str] = None,
    hoy: Optional[date] = None,
) -> bool:
    """Retorna True si ya pasaron al menos 2 días desde la fecha de la actividad."""
    ref_hoy = hoy or datetime.now(BALNEARIO_TZ).date()
    fecha_obj: Optional[date] = None
    if isinstance(fecha_val, datetime):
        fecha_obj = fecha_val.date()
    elif isinstance(fecha_val, date):
        fecha_obj = fecha_val
    elif isinstance(fecha_val, str) and fecha_val.strip():
        try:
            fecha_obj = date.fromisoformat(fecha_val.strip()[:10])
        except ValueError:
            fecha_obj = None

    if fecha_obj is None and fecha_uso_val:
        parsed = parse_fecha_uso(fecha_uso_val)
        if parsed:
            fecha_obj = parsed.date()

    if fecha_obj is None:
        return False
    return (ref_hoy - fecha_obj).days >= 2


def _construir_vouchers_empresa_lista(
    emp: models.Empresa,
    grupos_a_procesar: list[models.Grupo],
    servicios_permitidos: Optional[set[str]],
    grupos_permitidos_ids: Optional[set[int]],
    db: Session,
    incluir_expirados: bool = False,
) -> list[dict]:
    from .finanzas import get_asignaciones_pagadas

    try:
        habilitados = get_asignaciones_pagadas(emp.id, db)
    except Exception:
        habilitados = {}

    hoy_tz = datetime.now(BALNEARIO_TZ).date()

    # Agrupar asignaciones habilitadas por fecha_evento_id
    por_fecha_evento: dict[int, list[models.Asignacion]] = defaultdict(list)
    total_habilitadas_por_fe: dict[int, int] = defaultdict(int)

    for g_all in emp.grupos:
        for asig in g_all.asignaciones:
            if not asig.fecha_evento or not asig.fecha_evento.evento:
                continue
            if not habilitados.get(asig.id, False):
                continue
            if not incluir_expirados and _pasaron_dos_dias(asig.fecha_evento.fecha, hoy=hoy_tz):
                continue
            total_habilitadas_por_fe[asig.fecha_evento_id] += 1

    for grupo in grupos_a_procesar:
        for asig in grupo.asignaciones:
            if not asig.fecha_evento:
                continue
            if not habilitados.get(asig.id, False):
                continue
            fecha_evento = asig.fecha_evento
            evento = fecha_evento.evento
            if not evento:
                continue
            if servicios_permitidos is not None and (evento.tipo or "").upper() not in servicios_permitidos:
                continue
            fecha = fecha_evento.fecha
            if not incluir_expirados and _pasaron_dos_dias(fecha, hoy=hoy_tz):
                continue
            por_fecha_evento[fecha_evento.id].append(asig)

    resultado = []

    for fe_id, asigs in por_fecha_evento.items():
        fecha_evento = asigs[0].fecha_evento
        evento = fecha_evento.evento
        fecha = fecha_evento.fecha

        unused_asigs: list[models.Asignacion] = []
        used_items: list[tuple[models.Asignacion, models.Voucher]] = []

        for asig in asigs:
            v_usado = (
                db.query(models.Voucher)
                .filter(models.Voucher.asignacion_id == asig.id, models.Voucher.usado == True)
                .order_by(models.Voucher.id.desc())
                .first()
            )
            if v_usado:
                used_items.append((asig, v_usado))
            else:
                unused_asigs.append(asig)

        # 1) Procesar asignaciones NO usadas
        if unused_asigs:
            es_subset_restringido = (
                grupos_permitidos_ids is not None
                and len(asigs) < total_habilitadas_por_fe.get(fe_id, len(asigs))
            )

            if len(unused_asigs) > 1 and not es_subset_restringido:
                parent_voucher = get_or_create_parent_voucher(emp.id, fe_id, db)
                resumen = construir_resumen_asignaciones(unused_asigs, fecha_evento, emp, db)
                resultado.append({
                    "asignacion_id": unused_asigs[0].id,
                    "fecha_evento_id": fe_id,
                    "token": parent_voucher.token,
                    "voucher_id": parent_voucher.id,
                    "es_padre": len(resumen["grupos_detalle"]) > 1,
                    "usado": False,
                    "fecha_uso": None,
                    "evento": evento.nombre,
                    "tipo": evento.tipo,
                    "fecha": str(fecha),
                    "tematica": resumen["tematica"],
                    "tematica_descripcion": resumen["tematica_descripcion"],
                    "horario": resumen["horario"],
                    "complejo": resumen["complejo"],
                    "ubicacion": resumen["ubicacion"],
                    "maps_url": resumen["maps_url"],
                    "con_alcohol": fecha_evento.con_alcohol,
                    "es_mix_evento": bool(getattr(fecha_evento, "es_mix_evento", False)),
                    "empresa": emp.nombre,
                    "grupo": resumen["grupo_label"],
                    "grupos_count": len(resumen["grupos_detalle"]),
                    "grupos_detalle": resumen["grupos_detalle"],
                    "estudiantes": resumen["total_estudiantes"],
                    "padres": resumen["total_padres"],
                    "staff": resumen["total_staff"],
                    "pax": resumen["total_estudiantes"],
                    "es_opcional": resumen["es_opcional"],
                    "comida": resumen["comida"],
                    "descripcion": resumen["descripcion"],
                })
            else:
                for asig in unused_asigs:
                    v = get_or_create_single_voucher(asig.id, db)
                    resumen = construir_resumen_asignaciones([asig], fecha_evento, emp, db)
                    resultado.append({
                        "asignacion_id": asig.id,
                        "fecha_evento_id": fe_id,
                        "token": v.token,
                        "voucher_id": v.id,
                        "es_padre": False,
                        "usado": False,
                        "fecha_uso": None,
                        "evento": evento.nombre,
                        "tipo": evento.tipo,
                        "fecha": str(fecha),
                        "tematica": resumen["tematica"],
                        "tematica_descripcion": resumen["tematica_descripcion"],
                        "horario": resumen["horario"],
                        "complejo": resumen["complejo"],
                        "ubicacion": resumen["ubicacion"],
                        "maps_url": resumen["maps_url"],
                        "con_alcohol": fecha_evento.con_alcohol,
                        "es_mix_evento": bool(getattr(fecha_evento, "es_mix_evento", False)),
                        "empresa": emp.nombre,
                        "grupo": resumen["grupo_label"],
                        "grupos_count": 1,
                        "grupos_detalle": resumen["grupos_detalle"],
                        "estudiantes": resumen["total_estudiantes"],
                        "padres": resumen["total_padres"],
                        "staff": resumen["total_staff"],
                        "pax": resumen["total_estudiantes"],
                        "es_opcional": resumen["es_opcional"],
                        "comida": resumen["comida"],
                        "descripcion": resumen["descripcion"],
                    })

        # 2) Procesar asignaciones YA usadas (agrupando por parent_voucher_id si fueron quemadas juntas)
        if used_items:
            por_parent: dict[Optional[int], list[tuple[models.Asignacion, models.Voucher]]] = defaultdict(list)
            for asig, v_u in used_items:
                por_parent[v_u.parent_voucher_id].append((asig, v_u))

            for parent_vid, items_list in por_parent.items():
                if parent_vid is not None:
                    parent_v = db.get(models.Voucher, parent_vid)
                    asigs_grupo_used = [a for a, _ in items_list]
                    resumen = construir_resumen_asignaciones(asigs_grupo_used, fecha_evento, emp, db)
                    v_ref = parent_v or items_list[0][1]
                    resultado.append({
                        "asignacion_id": asigs_grupo_used[0].id,
                        "fecha_evento_id": fe_id,
                        "token": v_ref.token,
                        "voucher_id": v_ref.id,
                        "es_padre": len(resumen["grupos_detalle"]) > 1,
                        "usado": True,
                        "fecha_uso": v_ref.fecha_uso,
                        "evento": evento.nombre,
                        "tipo": evento.tipo,
                        "fecha": str(fecha),
                        "tematica": resumen["tematica"],
                        "tematica_descripcion": resumen["tematica_descripcion"],
                        "horario": resumen["horario"],
                        "complejo": resumen["complejo"],
                        "ubicacion": resumen["ubicacion"],
                        "maps_url": resumen["maps_url"],
                        "con_alcohol": fecha_evento.con_alcohol,
                        "es_mix_evento": bool(getattr(fecha_evento, "es_mix_evento", False)),
                        "empresa": emp.nombre,
                        "grupo": resumen["grupo_label"],
                        "grupos_count": len(resumen["grupos_detalle"]),
                        "grupos_detalle": resumen["grupos_detalle"],
                        "estudiantes": resumen["total_estudiantes"],
                        "padres": resumen["total_padres"],
                        "staff": resumen["total_staff"],
                        "pax": resumen["total_estudiantes"],
                        "es_opcional": resumen["es_opcional"],
                        "comida": resumen["comida"],
                        "descripcion": resumen["descripcion"],
                    })
                else:
                    for asig, v_u in items_list:
                        resumen = construir_resumen_asignaciones([asig], fecha_evento, emp, db)
                        resultado.append({
                            "asignacion_id": asig.id,
                            "fecha_evento_id": fe_id,
                            "token": v_u.token,
                            "voucher_id": v_u.id,
                            "es_padre": False,
                            "usado": True,
                            "fecha_uso": v_u.fecha_uso,
                            "evento": evento.nombre,
                            "tipo": evento.tipo,
                            "fecha": str(fecha),
                            "tematica": resumen["tematica"],
                            "tematica_descripcion": resumen["tematica_descripcion"],
                            "horario": resumen["horario"],
                            "complejo": resumen["complejo"],
                            "ubicacion": resumen["ubicacion"],
                            "maps_url": resumen["maps_url"],
                            "con_alcohol": fecha_evento.con_alcohol,
                            "es_mix_evento": bool(getattr(fecha_evento, "es_mix_evento", False)),
                            "empresa": emp.nombre,
                            "grupo": resumen["grupo_label"],
                            "grupos_count": 1,
                            "grupos_detalle": resumen["grupos_detalle"],
                            "estudiantes": resumen["total_estudiantes"],
                            "padres": resumen["total_padres"],
                            "staff": resumen["total_staff"],
                            "pax": resumen["total_estudiantes"],
                            "es_opcional": resumen["es_opcional"],
                            "comida": resumen["comida"],
                            "descripcion": resumen["descripcion"],
                        })

    return resultado


# =========================================================
# GET VOUCHERS POR EMPRESA (portal publico por codigo)
# =========================================================
@router.get("/empresa/{codigo_acceso}")
def vouchers_por_empresa(codigo_acceso: str, db: Session = Depends(get_db)):
    from sqlalchemy import func as sqlfunc

    codigo_norm = codigo_acceso.strip().lower()
    empresa = db.query(models.Empresa).filter(
        sqlfunc.lower(models.Empresa.codigo_acceso) == codigo_norm
    ).first()

    link_personalizado = None
    empresas = []

    if empresa:
        empresas = [empresa]
    else:
        link_personalizado = db.query(models.LinkPersonalizado).filter(
            sqlfunc.lower(models.LinkPersonalizado.token) == codigo_norm,
            models.LinkPersonalizado.activo == True
        ).first()
        if link_personalizado:
            if not link_personalizado.incluir_vouchers:
                raise HTTPException(403, "Este link personalizado no tiene acceso a los vouchers")
            
            if link_personalizado.empresas_ids:
                if link_personalizado.empresas_ids.strip() == "*":
                    empresas = db.query(models.Empresa).order_by(models.Empresa.nombre.asc()).all()
                else:
                    emp_ids = [int(x.strip()) for x in link_personalizado.empresas_ids.split(",") if x.strip().isdigit()]
                    if emp_ids:
                        empresas = db.query(models.Empresa).filter(models.Empresa.id.in_(emp_ids)).order_by(models.Empresa.nombre.asc()).all()
            if not empresas and link_personalizado.empresa_id:
                emp = db.get(models.Empresa, link_personalizado.empresa_id)
                if emp:
                    empresas = [emp]

    if not empresas:
        raise HTTPException(404, "Codigo de acceso invalido")

    servicios_permitidos = None
    grupos_permitidos_ids = None
    if link_personalizado:
        if link_personalizado.servicios_permitidos:
            servicios_permitidos = set(s.strip().upper() for s in link_personalizado.servicios_permitidos.split(",") if s.strip())
        if link_personalizado.grupos_permitidos:
            grupos_permitidos_ids = set(int(x.strip()) for x in link_personalizado.grupos_permitidos.split(",") if x.strip().isdigit())

    resultado = []
    for emp in empresas:
        grupos_a_procesar = emp.grupos
        if grupos_permitidos_ids:
            grupos_a_procesar = [g for g in grupos_a_procesar if g.id in grupos_permitidos_ids]
        resultado.extend(
            _construir_vouchers_empresa_lista(
                emp=emp,
                grupos_a_procesar=grupos_a_procesar,
                servicios_permitidos=servicios_permitidos,
                grupos_permitidos_ids=grupos_permitidos_ids,
                db=db,
                incluir_expirados=False,
            )
        )

    resultado.sort(key=lambda x: x["fecha"])

    # ── Almuerzos / Cenas (comidas en restaurante) ──────────────────────────
    hoy_tz = datetime.now(BALNEARIO_TZ).date()
    cutoff_2d = hoy_tz - timedelta(days=2)

    archivados_keys = set()
    grupo_ids_visibles = [
        g.id
        for emp in empresas
        for g in (
            [gr for gr in emp.grupos if gr.id in grupos_permitidos_ids]
            if grupos_permitidos_ids
            else emp.grupos
        )
    ]
    if grupo_ids_visibles:
        rows_archivados = (
            db.query(
                models.Voucher.id,
                models.Voucher.parent_voucher_id,
                models.Evento.tipo,
            )
            .join(models.Asignacion, models.Voucher.asignacion_id == models.Asignacion.id)
            .join(models.FechaEvento, models.Asignacion.fecha_evento_id == models.FechaEvento.id)
            .join(models.Evento, models.FechaEvento.evento_id == models.Evento.id)
            .filter(models.Asignacion.grupo_id.in_(grupo_ids_visibles))
            .filter(models.Voucher.usado == True)
            .filter(models.FechaEvento.fecha <= cutoff_2d)
            .all()
        )
        for v_id, parent_vid, ev_tipo in rows_archivados:
            if servicios_permitidos is not None and (ev_tipo or "").upper() not in servicios_permitidos:
                continue
            archivados_keys.add(f"parent-{parent_vid}" if parent_vid else f"single-{v_id}")

    archivados_comidas = 0
    comidas_resultado = []
    for emp in empresas:
        grupos_a_procesar = emp.grupos
        if grupos_permitidos_ids:
            grupos_a_procesar = [g for g in grupos_a_procesar if g.id in grupos_permitidos_ids]

        for grupo in grupos_a_procesar:
            anotacion = db.query(models.AnotacionGrupo).filter(
                models.AnotacionGrupo.grupo_id == grupo.id
            ).first()
            if not anotacion:
                continue
            for comida in anotacion.comidas:
                # Sacar del visual las comidas ya marcadas cuya fecha pasó hace >= 2 días
                if comida.usado and _pasaron_dos_dias(comida.fecha, comida.fecha_uso, hoy=hoy_tz):
                    archivados_comidas += 1
                    continue

                # Asegurar token y voucher
                if not comida.token:
                    import secrets as _sec
                    comida.token = _sec.token_urlsafe(16)
                    db.commit()
                v_comida = db.query(models.Voucher).filter(
                    models.Voucher.comida_id == comida.id
                ).first()
                if not v_comida:
                    v_comida = models.Voucher(
                        token=comida.token,
                        comida_id=comida.id,
                        asignacion_id=None,
                        usado=False
                    )
                    db.add(v_comida)
                    db.commit()

                comidas_resultado.append({
                    "comida_id": comida.id,
                    "token": comida.token,
                    "voucher_id": v_comida.id,
                    "usado": bool(comida.usado),
                    "fecha_uso": comida.fecha_uso if comida.usado else None,
                    "tipo_comida": comida.tipo_comida,
                    "lugar": comida.lugar,
                    "ubicacion": getattr(comida, "ubicacion", None),
                    "maps_url": getattr(comida, "maps_url", None),
                    "fecha": str(comida.fecha) if comida.fecha else None,
                    "hora": comida.hora,
                    "cant_pax": comida.cant_pax,
                    "empresa": emp.nombre,
                    "grupo": grupo.nombre,
                })

    comidas_resultado.sort(key=lambda x: x["fecha"] or "")

    nombre_empresa_display = empresas[0].nombre if len(empresas) == 1 else ("Todas las empresas" if (link_personalizado and link_personalizado.empresas_ids == "*") else f"{len(empresas)} Empresas")

    return {
        "empresa": nombre_empresa_display,
        "codigo": codigo_acceso,
        "es_personalizado": bool(link_personalizado),
        "nombre_link": link_personalizado.nombre if link_personalizado else None,
        "vouchers": resultado,
        "comidas": comidas_resultado,
        "archivados_historial": len(archivados_keys) + archivados_comidas,
    }


@router.get("/imprimibles-empresa/{empresa_id}")
def imprimibles_por_empresa(empresa_id: int, db: Session = Depends(get_db)):
    """Devuelve los vouchers habilitados de una empresa colapsados por evento (QR padre)."""
    empresa = db.get(models.Empresa, empresa_id)
    if not empresa:
        raise HTTPException(404, "Empresa no encontrada")

    items = _construir_vouchers_empresa_lista(
        emp=empresa,
        grupos_a_procesar=empresa.grupos,
        servicios_permitidos=None,
        grupos_permitidos_ids=None,
        db=db,
        incluir_expirados=True,
    )
    items.sort(key=lambda x: (x["fecha"], x["evento"]))
    return items


def _format_ubicacion_png(complejo: Optional[str], ubicacion: Optional[str]) -> Optional[str]:
    comp = (complejo or "").strip()
    ubic = (ubicacion or "").strip()
    is_url = ubic.lower().startswith(("http://", "https://"))
    if comp and ubic and not is_url:
        return f"{comp} — {ubic}"
    if comp:
        return comp
    if ubic and not is_url:
        return ubic
    return None


def _render_voucher_png(
    token: str,
    empresa_nombre: str,
    grupo_label: str,
    servicio_nombre: str,
    fecha_str: str,
    estudiantes: int,
    padres: int,
    staff: int,
    es_padre: bool = False,
    grupos_count: int = 1,
    es_opcional: bool = False,
    descripcion: Optional[str] = None,
    horario: Optional[str] = None,
    complejo: Optional[str] = None,
    ubicacion: Optional[str] = None,
    maps_url: Optional[str] = None,
) -> bytes:
    qr = qrcode.QRCode(version=1, box_size=6, border=2)
    qr.add_data(token)
    qr.make(fit=True)
    qr_img = qr.make_image(fill_color="black", back_color="white").convert("RGB")

    font_paths = [
        "arial.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
    ]

    def load_font(size):
        for path in font_paths:
            try:
                return ImageFont.truetype(path, size)
            except Exception:
                continue
        return ImageFont.load_default()

    font_main = load_font(32)
    font_sub = load_font(19)
    font_small = load_font(15)
    font_label = load_font(14)

    grupo_lines = textwrap.wrap(grupo_label or "—", width=44) or ["—"]
    desc_lines = textwrap.wrap(descripcion, width=52) if descripcion else []

    servicio_desc = servicio_nombre or ""
    if horario:
        servicio_desc += f" ({horario})"
    servicio_lines = textwrap.wrap(servicio_desc, width=44) or ["—"]

    ubicacion_texto = _format_ubicacion_png(complejo, ubicacion)
    ubicacion_lines = textwrap.wrap(ubicacion_texto, width=52) if ubicacion_texto else []

    # Calcular altura dinámica para que nada se superponga
    y = 26 + 44 + 14  # encabezado + linea
    if es_padre:
        y = 104
    else:
        y = 84
    y += 20  # empresa
    y += 18 + len(grupo_lines) * 24 + 8  # grupo
    y += 18 + len(servicio_lines) * 24 + 8  # servicio
    if ubicacion_lines:
        y += 18 + len(ubicacion_lines) * 20 + 8  # ubicacion
    if desc_lines:
        y += 18 + len(desc_lines) * 20 + 8  # descripcion
    y += 18 + 30  # fecha
    y += 18 + 28 + 20  # pax/padres/staff + margen inferior

    width = 800
    height = max(320, y)

    color_bg = (255, 255, 255)
    color_accent = (124, 58, 237) if es_padre else (37, 99, 235)
    color_text = (15, 23, 42)
    color_label = (100, 116, 139)

    img = Image.new("RGB", (width, height), color=color_bg)
    draw = ImageDraw.Draw(img)

    draw.rectangle([0, 0, 15, height], fill=color_accent)

    draw.text((40, 26), "CAMBORIÚ ESTUDIANTIL", fill=color_accent, font=font_main)
    if es_padre:
        badge_txt = f"QR PADRE · {grupos_count} GRUPOS"
        draw.rectangle([40, 68, 260, 92], fill=color_accent)
        draw.text((50, 72), badge_txt, fill=(255, 255, 255), font=font_label)
        cur_y = 104
    else:
        draw.line([40, 68, 510, 68], fill=color_accent, width=2)
        cur_y = 84

    draw.text((40, cur_y), f"EMPRESA: {empresa_nombre}", fill=color_label, font=font_label)
    cur_y += 20
    draw.text((40, cur_y), "GRUPO(S):", fill=color_label, font=font_label)
    cur_y += 18
    for line in grupo_lines:
        draw.text((40, cur_y), line, fill=color_text, font=font_sub)
        cur_y += 24
    cur_y += 8

    draw.text((40, cur_y), "SERVICIO:", fill=color_label, font=font_label)
    cur_y += 18
    for line in servicio_lines:
        draw.text((40, cur_y), line, fill=color_text, font=font_sub)
        cur_y += 24
    cur_y += 8

    if ubicacion_lines:
        draw.text((40, cur_y), "LUGAR / UBICACIÓN:", fill=color_label, font=font_label)
        cur_y += 18
        for line in ubicacion_lines:
            draw.text((40, cur_y), line, fill=color_text, font=font_small)
            cur_y += 20
        cur_y += 8

    if desc_lines:
        draw.text((40, cur_y), "DESCRIPCIÓN:", fill=color_label, font=font_label)
        cur_y += 18
        for line in desc_lines:
            draw.text((40, cur_y), line, fill=(51, 65, 85), font=font_small)
            cur_y += 20
        cur_y += 8

    draw.text((40, cur_y), "FECHA:", fill=color_label, font=font_label)
    cur_y += 18
    draw.text((40, cur_y), str(fecha_str), fill=color_text, font=font_sub)
    cur_y += 30

    label_pax = "PAX / PADRES / STAFF (OPCIONAL):" if es_opcional else "PAX / PADRES / STAFF:"
    color_pax = (234, 88, 12) if es_opcional else color_label
    texto_pax = f"PAX: {estudiantes}   |   PADRES: {padres}   |   STAFF: {staff}"
    if es_opcional:
        texto_pax += " [OPCIONAL]"
    draw.text((40, cur_y), label_pax, fill=color_pax, font=font_label)
    cur_y += 18
    draw.text((40, cur_y), texto_pax, fill=(234, 88, 12) if es_opcional else color_text, font=font_sub)

    draw.text((550, 20), f"ID: {token[:8].upper()}", fill=color_label, font=font_label)

    qr_side = 220
    qr_img = qr_img.resize((qr_side, qr_side))
    qr_y = max(44, (height - qr_side) // 2)
    img.paste(qr_img, (540, qr_y))

    draw.rectangle([0, 0, width - 1, height - 1], outline=(51, 65, 85), width=2)

    img_byte_arr = io.BytesIO()
    img.save(img_byte_arr, format="PNG")
    return img_byte_arr.getvalue()


@router.get("/generate/{asignacion_id}")
def generate_voucher(asignacion_id: int, db: Session = Depends(get_db)):
    from .finanzas import get_asignaciones_pagadas

    asignacion = db.query(models.Asignacion).filter(models.Asignacion.id == asignacion_id).first()
    if not asignacion:
        raise HTTPException(404, "Asignación no encontrada")

    habilitados = get_asignaciones_pagadas(asignacion.grupo.empresa_id, db)
    if not habilitados.get(asignacion_id, False):
        raise HTTPException(403, "Voucher bloqueado por falta de pago")

    grupo = asignacion.grupo
    fecha_evento = asignacion.fecha_evento
    evento = fecha_evento.evento
    empresa = grupo.empresa

    voucher = get_or_create_single_voucher(asignacion_id, db)
    resumen = construir_resumen_asignaciones([asignacion], fecha_evento, empresa, db)

    png_bytes = _render_voucher_png(
        token=voucher.token,
        empresa_nombre=empresa.nombre,
        grupo_label=resumen["grupo_label"],
        servicio_nombre=evento.nombre,
        fecha_str=str(fecha_evento.fecha),
        estudiantes=resumen["total_estudiantes"],
        padres=resumen["total_padres"],
        staff=resumen["total_staff"],
        es_padre=False,
        grupos_count=1,
        es_opcional=resumen["es_opcional"],
        descripcion=resumen["descripcion"],
        horario=resumen["horario"],
        complejo=resumen["complejo"],
        ubicacion=resumen["ubicacion"],
        maps_url=resumen["maps_url"],
    )
    return Response(content=png_bytes, media_type="image/png")


@router.get("/generate-token/{token}")
def generate_voucher_by_token(token: str, db: Session = Depends(get_db)):
    from .finanzas import get_asignaciones_pagadas

    voucher = db.query(models.Voucher).filter(models.Voucher.token == token).first()
    if not voucher:
        raise HTTPException(404, "Voucher no encontrado")

    if voucher.comida_id:
        return generate_voucher_comida(voucher.comida_id, db)

    if voucher.empresa_id and voucher.fecha_evento_id and voucher.asignacion_id is None:
        empresa = db.get(models.Empresa, voucher.empresa_id)
        fecha_evento = db.get(models.FechaEvento, voucher.fecha_evento_id)
        if not empresa or not fecha_evento or not fecha_evento.evento:
            raise HTTPException(404, "Evento o empresa no encontrados")

        habilitados = get_asignaciones_pagadas(empresa.id, db)
        asigs = (
            db.query(models.Asignacion)
            .join(models.Grupo)
            .filter(
                models.Grupo.empresa_id == empresa.id,
                models.Asignacion.fecha_evento_id == fecha_evento.id,
            )
            .all()
        )
        asigs_habilitadas = [a for a in asigs if habilitados.get(a.id, False)]
        if not asigs_habilitadas:
            raise HTTPException(403, "Voucher bloqueado por falta de pago")

        if voucher.usado:
            # Si ya fue quemado, priorizar las asignaciones vinculadas a este voucher padre
            cubiertas = [
                a for a in asigs_habilitadas
                if db.query(models.Voucher.id).filter(
                    models.Voucher.asignacion_id == a.id,
                    models.Voucher.parent_voucher_id == voucher.id,
                ).first()
            ]
            target_asigs = cubiertas or asigs_habilitadas
        else:
            target_asigs = [
                a for a in asigs_habilitadas
                if not db.query(models.Voucher.id).filter(
                    models.Voucher.asignacion_id == a.id,
                    models.Voucher.usado == True,
                ).first()
            ] or asigs_habilitadas

        resumen = construir_resumen_asignaciones(target_asigs, fecha_evento, empresa, db)
        png_bytes = _render_voucher_png(
            token=voucher.token,
            empresa_nombre=empresa.nombre,
            grupo_label=resumen["grupo_label"],
            servicio_nombre=fecha_evento.evento.nombre,
            fecha_str=str(fecha_evento.fecha),
            estudiantes=resumen["total_estudiantes"],
            padres=resumen["total_padres"],
            staff=resumen["total_staff"],
            es_padre=len(resumen["grupos_detalle"]) > 1,
            grupos_count=len(resumen["grupos_detalle"]),
            es_opcional=resumen["es_opcional"],
            descripcion=resumen["descripcion"],
            horario=resumen["horario"],
            complejo=resumen["complejo"],
            ubicacion=resumen["ubicacion"],
            maps_url=resumen["maps_url"],
        )
        return Response(content=png_bytes, media_type="image/png")

    if voucher.asignacion_id:
        return generate_voucher(voucher.asignacion_id, db)

    raise HTTPException(400, "Voucher sin asignación asociada")


# =========================================================
# GET / GENERATE VOUCHER IMAGEN PARA COMIDA (Almuerzo / Cena)
# =========================================================
@router.get("/comida/{comida_id}")
def generate_voucher_comida(comida_id: int, db: Session = Depends(get_db)):
    comida = db.query(models.ComidaGrupo).filter(models.ComidaGrupo.id == comida_id).first()
    if not comida:
        raise HTTPException(404, "Comida no encontrada")

    anotacion = comida.anotacion
    grupo = anotacion.grupo if anotacion else None
    empresa = grupo.empresa if grupo else None

    # Generar token si no tiene
    if not comida.token:
        import secrets
        comida.token = secrets.token_urlsafe(16)
        db.commit()

    # Crear/sincronizar voucher si no existe
    voucher_comida = db.query(models.Voucher).filter(models.Voucher.comida_id == comida.id).first()
    if not voucher_comida:
        voucher_comida = models.Voucher(
            token=comida.token,
            comida_id=comida.id,
            asignacion_id=None,
            usado=False
        )
        db.add(voucher_comida)
        db.commit()

    # GENERAR QR
    qr = qrcode.QRCode(version=1, box_size=6, border=2)
    qr.add_data(comida.token)
    qr.make(fit=True)
    qr_img = qr.make_image(fill_color="black", back_color="white").convert("RGB")

    # DISEÑAR VOUCHER — estilo consistente con el existente y altura dinámica
    ubicacion_raw = (getattr(comida, "ubicacion", None) or "").strip()
    ubicacion_is_url = ubicacion_raw.lower().startswith(("http://", "https://"))
    ubicacion_lines = textwrap.wrap(ubicacion_raw, width=48) if (ubicacion_raw and not ubicacion_is_url) else []

    width = 800
    extra_h = (20 + len(ubicacion_lines) * 20 + 6) if ubicacion_lines else 0
    height = max(340, 320 + extra_h)
    color_bg = (255, 255, 255)
    color_accent = (30, 58, 95)   # #1e3a5f (azul marino del sistema)
    color_green = (22, 163, 74)   # verde para almuerzo
    color_indigo = (67, 56, 202)  # índigo para cena
    color_text = (15, 23, 42)
    color_label = (100, 116, 139)

    tipo_lower = (comida.tipo_comida or "").lower()
    if tipo_lower == "almuerzo":
        color_tipo = color_green
        icono_tipo = "ALMUERZO"
    elif tipo_lower == "cena":
        color_tipo = color_indigo
        icono_tipo = "CENA"
    else:
        color_tipo = color_accent
        icono_tipo = (comida.tipo_comida or "COMIDA").upper()

    img = Image.new('RGB', (width, height), color=color_bg)
    draw = ImageDraw.Draw(img)

    # Banda lateral de color
    draw.rectangle([0, 0, 15, height], fill=color_tipo)

    # Cargar fuentes
    try:
        font_paths = [
            "arial.ttf",
            "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
            "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf"
        ]
        def load_font(size):
            for path in font_paths:
                try:
                    return ImageFont.truetype(path, size)
                except:
                    continue
            return ImageFont.load_default()
        font_main = load_font(34)
        font_sub  = load_font(20)
        font_small = load_font(15)
        font_label = load_font(15)
        font_tipo  = load_font(26)
    except:
        font_main = font_sub = font_small = font_label = font_tipo = ImageFont.load_default()

    # Encabezado
    draw.text((40, 22), "CAMBORIÚ ESTUDIANTIL", fill=color_accent, font=font_main)
    draw.line([40, 65, 510, 65], fill=color_tipo, width=2)

    # Badge de tipo (almuerzo / cena / desayuno)
    draw.rectangle([40, 72, 180, 100], fill=color_tipo)
    draw.text((50, 76), icono_tipo, fill=(255, 255, 255), font=font_label)

    # Empresa / Grupo
    nombre_empresa = empresa.nombre if empresa else "—"
    nombre_grupo   = grupo.nombre   if grupo   else "—"
    draw.text((40, 110), "EMPRESA / GRUPO:", fill=color_label, font=font_label)
    draw.text((40, 128), f"{nombre_empresa}  —  {nombre_grupo}", fill=color_text, font=font_sub)

    # Restaurante
    lugar_txt = comida.lugar or "—"
    draw.text((40, 162), "RESTAURANTE:", fill=color_label, font=font_label)
    draw.text((40, 180), lugar_txt, fill=color_tipo, font=font_sub)

    cur_y = 215
    if ubicacion_lines:
        draw.text((40, cur_y), "UBICACIÓN:", fill=color_label, font=font_label)
        cur_y += 18
        for line in ubicacion_lines:
            draw.text((40, cur_y), line, fill=color_text, font=font_small)
            cur_y += 20
        cur_y += 6

    # Fecha y hora
    fecha_txt = comida.fecha or "—"
    hora_txt  = comida.hora or ""
    fecha_hora = f"{fecha_txt}  {hora_txt}".strip()
    draw.text((40, cur_y), "FECHA / HORA:", fill=color_label, font=font_label)
    draw.text((40, cur_y + 18), fecha_hora, fill=color_text, font=font_sub)
    cur_y += 53

    # PAX
    pax_txt = f"{comida.cant_pax} PAX" if comida.cant_pax else "—"
    draw.text((40, cur_y), "PAGANTES:", fill=color_label, font=font_label)
    draw.text((40, cur_y + 18), pax_txt, fill=color_text, font=font_sub)

    # Token ID (esquina superior derecha)
    token_short = (comida.token or "")[:8].upper()
    draw.text((550, 18), f"ID: {token_short}", fill=color_label, font=font_label)

    # Pegar QR
    qr_side = 220
    qr_img = qr_img.resize((qr_side, qr_side))
    qr_y = max(44, (height - qr_side) // 2)
    img.paste(qr_img, (540, qr_y))

    # Borde exterior
    draw.rectangle([0, 0, width - 1, height - 1], outline=(51, 65, 85), width=2)

    img_byte_arr = io.BytesIO()
    img.save(img_byte_arr, format='PNG')
    img_byte_arr = img_byte_arr.getvalue()

    return Response(content=img_byte_arr, media_type="image/png")


@router.post("/comida/validate")
def validate_voucher_comida(token_data: dict, db: Session = Depends(get_db)):
    """Valida y marca como usado un voucher de comida (almuerzo / cena)."""
    token = token_data.get("token")
    if not token:
        raise HTTPException(400, "Token requerido")

    comida = db.query(models.ComidaGrupo).filter(models.ComidaGrupo.token == token).first()
    if not comida:
        return JSONResponse({"status": "error", "message": "Voucher inválido"}, status_code=404)

    if comida.usado:
        return JSONResponse(
            {"status": "error", "message": f"Voucher ya fue usado el {comida.fecha_uso}"},
            status_code=400
        )

    fecha_uso_str = datetime.now(BALNEARIO_TZ).isoformat()
    comida.usado = True
    comida.fecha_uso = fecha_uso_str

    # Sincronizar el Voucher asociado
    v = db.query(models.Voucher).filter(models.Voucher.comida_id == comida.id).first()
    if v:
        v.usado = True
        v.fecha_uso = fecha_uso_str

    db.commit()

    anotacion = comida.anotacion
    grupo = anotacion.grupo if anotacion else None
    empresa = grupo.empresa if grupo else None

    return {
        "status": "success",
        "message": "Voucher de comida validado con éxito",
        "detalle": {
            "tipo": comida.tipo_comida,
            "fecha": comida.fecha,
            "hora": comida.hora,
            "lugar": comida.lugar,
            "ubicacion": getattr(comida, "ubicacion", None),
            "maps_url": getattr(comida, "maps_url", None),
            "cant_pax": comida.cant_pax,
            "empresa": empresa.nombre if empresa else None,
            "grupo": grupo.nombre if grupo else None,
        }
    }


def _render_qr_only_png(token: str) -> bytes:
    qr = qrcode.QRCode(version=1, box_size=10, border=3)
    qr.add_data(token)
    qr.make(fit=True)
    qr_img = qr.make_image(fill_color="black", back_color="white")
    img_byte_arr = io.BytesIO()
    qr_img.save(img_byte_arr, format="PNG")
    return img_byte_arr.getvalue()


@router.get("/qr/{asignacion_id}")
def get_qr_only(asignacion_id: int, db: Session = Depends(get_db)):
    from .finanzas import get_asignaciones_pagadas

    asignacion = db.query(models.Asignacion).filter(models.Asignacion.id == asignacion_id).first()
    if not asignacion:
        raise HTTPException(404, "Asignacion no encontrada")

    habilitados = get_asignaciones_pagadas(asignacion.grupo.empresa_id, db)
    if not habilitados.get(asignacion_id, False):
        raise HTTPException(403, "Voucher bloqueado por falta de pago")

    voucher = get_or_create_single_voucher(asignacion_id, db)
    return Response(content=_render_qr_only_png(voucher.token), media_type="image/png")


@router.get("/qr-token/{token}")
def get_qr_by_token(token: str, db: Session = Depends(get_db)):
    from .finanzas import get_asignaciones_pagadas

    voucher = db.query(models.Voucher).filter(models.Voucher.token == token).first()
    if not voucher:
        raise HTTPException(404, "Voucher no encontrado")

    if voucher.empresa_id and voucher.fecha_evento_id and voucher.asignacion_id is None:
        habilitados = get_asignaciones_pagadas(voucher.empresa_id, db)
        asigs = (
            db.query(models.Asignacion)
            .join(models.Grupo)
            .filter(
                models.Grupo.empresa_id == voucher.empresa_id,
                models.Asignacion.fecha_evento_id == voucher.fecha_evento_id,
            )
            .all()
        )
        if not any(habilitados.get(a.id, False) for a in asigs):
            raise HTTPException(403, "Voucher bloqueado por falta de pago")
    elif voucher.asignacion_id:
        asignacion = db.get(models.Asignacion, voucher.asignacion_id)
        if not asignacion or not asignacion.grupo:
            raise HTTPException(404, "Asignacion no encontrada")
        habilitados = get_asignaciones_pagadas(asignacion.grupo.empresa_id, db)
        if not habilitados.get(asignacion.id, False):
            raise HTTPException(403, "Voucher bloqueado por falta de pago")

    return Response(content=_render_qr_only_png(voucher.token), media_type="image/png")


def parse_fecha_uso(raw: str | None):
    if not raw:
        return None
    try:
        return datetime.fromisoformat(raw)
    except ValueError:
        pass
    formatos = ["%Y-%m-%d %H:%M:%S %Z", "%Y-%m-%d %H:%M:%S"]
    for fmt in formatos:
        try:
            return datetime.strptime(raw, fmt)
        except ValueError:
            continue
    return None


def _build_validate_response(
    fecha_evento: models.FechaEvento,
    empresa_nombre: Optional[str],
    resumen: dict,
) -> dict:
    inicio_dt, fin_dt, etiqueta = build_event_window(fecha_evento)
    return {
        "status": "success",
        "message": "Voucher validado con éxito",
        "detalle": {
            "es_padre": len(resumen["grupos_detalle"]) > 1,
            "empresa": empresa_nombre,
            "grupo": resumen["grupo_label"],
            "grupos_count": len(resumen["grupos_detalle"]),
            "grupos_detalle": resumen["grupos_detalle"],
            "servicio": fecha_evento.evento.nombre,
            "fecha": str(fecha_evento.fecha),
            "tematica": resumen["tematica"],
            "tematica_descripcion": resumen["tematica_descripcion"],
            "horario": resumen["horario"],
            "complejo": resumen["complejo"],
            "ubicacion": resumen["ubicacion"],
            "maps_url": resumen["maps_url"],
            "comida": resumen["comida"],
            "con_alcohol": fecha_evento.con_alcohol,
            "es_mix_evento": bool(getattr(fecha_evento, "es_mix_evento", False)),
            "descripcion": resumen["descripcion"],
            "es_opcional": resumen["es_opcional"],
            "estructura_grupo": {
                "pax": resumen["total_estudiantes"],
                "padres": resumen["total_padres"],
                "staff": resumen["total_staff"],
                "guias": resumen["total_staff"],
                "es_opcional": resumen["es_opcional"],
            },
            "ventana": {
                "inicio": inicio_dt.isoformat(),
                "fin": fin_dt.isoformat(),
                "label": etiqueta,
            },
        },
    }


@router.post("/validate")
def validate_voucher(token_data: dict, db: Session = Depends(get_db)):
    token = token_data.get("token")
    if not token:
        raise HTTPException(400, "Token requerido")

    fecha_evento_id = token_data.get("fecha_evento_id")
    if not fecha_evento_id:
        raise HTTPException(400, "Debe seleccionar un evento antes de validar")

    fecha_evento_seleccionada = db.get(models.FechaEvento, fecha_evento_id)
    if not fecha_evento_seleccionada:
        raise HTTPException(404, "Evento seleccionado no existe")

    voucher = db.query(models.Voucher).filter(models.Voucher.token == token).first()
    if not voucher:
        return JSONResponse({"status": "error", "message": "Voucher Inválido"}, status_code=404)

    if voucher.usado:
        return JSONResponse({"status": "error", "message": f"Voucher ya fue usado el {voucher.fecha_uso}"}, status_code=400)

    # Caso 1: QR Padre (empresa + fecha_evento)
    if voucher.empresa_id and voucher.fecha_evento_id and voucher.asignacion_id is None:
        if voucher.fecha_evento_id != fecha_evento_seleccionada.id:
            fecha_correcta = db.get(models.FechaEvento, voucher.fecha_evento_id)
            if not fecha_correcta:
                return JSONResponse({"status": "error", "message": "El evento del voucher no existe"}, status_code=404)
            _, _, etiqueta = build_event_window(fecha_correcta)
            return JSONResponse({
                "status": "error",
                "message": f"Este voucher corresponde a {fecha_correcta.evento.nombre} el {fecha_correcta.fecha} ({etiqueta}).",
                "detalle": {
                    "servicio": fecha_correcta.evento.nombre,
                    "fecha": str(fecha_correcta.fecha),
                    "ventana": etiqueta,
                },
            }, status_code=400)

        from .finanzas import get_asignaciones_pagadas
        empresa = db.get(models.Empresa, voucher.empresa_id)
        fecha_evento = db.get(models.FechaEvento, voucher.fecha_evento_id)
        if not empresa or not fecha_evento or not fecha_evento.evento:
            raise HTTPException(404, "Evento o empresa del voucher no encontrados")

        habilitados = get_asignaciones_pagadas(empresa.id, db)
        asigs = (
            db.query(models.Asignacion)
            .join(models.Grupo)
            .filter(
                models.Grupo.empresa_id == empresa.id,
                models.Asignacion.fecha_evento_id == fecha_evento.id,
            )
            .all()
        )
        asigs_cubiertas = []
        for a in asigs:
            if not habilitados.get(a.id, False):
                continue
            ya_usada = (
                db.query(models.Voucher.id)
                .filter(models.Voucher.asignacion_id == a.id, models.Voucher.usado == True)
                .first()
            )
            if not ya_usada:
                asigs_cubiertas.append(a)

        if not asigs_cubiertas:
            return JSONResponse(
                {"status": "error", "message": "No hay grupos habilitados pendientes de uso para este voucher"},
                status_code=400,
            )

        resumen = construir_resumen_asignaciones(asigs_cubiertas, fecha_evento, empresa, db)
        res_detalle = _build_validate_response(fecha_evento, empresa.nombre, resumen)

        now_str = datetime.now(BALNEARIO_TZ).isoformat()
        voucher.usado = True
        voucher.fecha_uso = now_str
        for a in asigs_cubiertas:
            child_v = (
                db.query(models.Voucher)
                .filter(models.Voucher.asignacion_id == a.id, models.Voucher.usado == False)
                .first()
            )
            if not child_v:
                child_v = models.Voucher(
                    token=generate_unique_token(db),
                    asignacion_id=a.id,
                )
                db.add(child_v)
            child_v.usado = True
            child_v.fecha_uso = now_str
            child_v.parent_voucher_id = voucher.id
        db.commit()

        return res_detalle

    # Caso 2: Voucher individual por asignación
    asig = voucher.asignacion
    if not asig or not asig.fecha_evento or not asig.grupo:
        return JSONResponse({"status": "error", "message": "Voucher sin asignación válida"}, status_code=400)

    if asig.fecha_evento_id != fecha_evento_seleccionada.id:
        fecha_correcta = asig.fecha_evento
        _, _, etiqueta = build_event_window(fecha_correcta)
        return JSONResponse({
            "status": "error",
            "message": f"Este voucher corresponde a {fecha_correcta.evento.nombre} el {fecha_correcta.fecha} ({etiqueta}).",
            "detalle": {
                "servicio": fecha_correcta.evento.nombre,
                "fecha": str(fecha_correcta.fecha),
                "ventana": etiqueta,
            },
        }, status_code=400)

    empresa = asig.grupo.empresa
    resumen = construir_resumen_asignaciones([asig], asig.fecha_evento, empresa, db)
    res_detalle = _build_validate_response(
        asig.fecha_evento,
        empresa.nombre if empresa else None,
        resumen,
    )

    # Marcar como usado
    voucher.usado = True
    voucher.fecha_uso = datetime.now(BALNEARIO_TZ).isoformat()
    db.commit()

    return res_detalle


@router.get("/reporte")
def reporte_vouchers(
    desde: date | None = None,
    hasta: date | None = None,
    evento_id: int | None = None,
    empresa_id: int | None = None,
    db: Session = Depends(get_db)
):
    base_query = (
        db.query(models.Voucher)
        .join(models.Asignacion)
        .join(models.FechaEvento)
        .join(models.Evento)
        .join(models.Grupo)
        .join(models.Empresa)
        .filter(models.Voucher.usado == True)
        .filter(models.Voucher.fecha_uso.isnot(None))
    )

    if evento_id:
        base_query = base_query.filter(models.FechaEvento.evento_id == evento_id)

    if empresa_id:
        base_query = base_query.filter(models.Grupo.empresa_id == empresa_id)

    if desde:
        base_query = base_query.filter(func.substr(models.Voucher.fecha_uso, 1, 10) >= desde.isoformat())
    if hasta:
        base_query = base_query.filter(func.substr(models.Voucher.fecha_uso, 1, 10) <= hasta.isoformat())

    base_query = base_query.order_by(models.Voucher.fecha_uso.desc())

    resultados = []
    for voucher in base_query.all():
        asignacion = voucher.asignacion
        if not asignacion or not asignacion.grupo or not asignacion.fecha_evento:
            continue

        grupo = asignacion.grupo
        empresa = grupo.empresa
        fecha_evento = asignacion.fecha_evento
        evento = fecha_evento.evento

        scan_dt = parse_fecha_uso(voucher.fecha_uso)
        scan_fecha = scan_dt.date().isoformat() if scan_dt else None
        scan_hora = scan_dt.strftime("%H:%M:%S") if scan_dt else None

        est_v, pdr_v, gui_v = obtener_desglose_asignacion(asignacion)
        pax_voucher_val = est_v + pdr_v + gui_v
        es_opc_val = bool(getattr(asignacion, "es_opcional", False))

        resultados.append({
            "voucher_id": voucher.id,
            "token": voucher.token,
            "scan_fecha": scan_fecha,
            "scan_hora": scan_hora,
            "fecha_evento": str(fecha_evento.fecha),
            "evento": evento.nombre if evento else None,
            "evento_tipo": evento.tipo if evento else None,
            "empresa": empresa.nombre if empresa else None,
            "empresa_id": empresa.id if empresa else None,
            "grupo": grupo.nombre,
            "grupo_id": grupo.id,
            "es_opcional": es_opc_val,
            "estudiantes": est_v,
            "padres": pdr_v,
            "guias": gui_v,
            "pax": pax_voucher_val,
        })

    return resultados


@router.get("/reporte/excel")
def exportar_reporte_vouchers_excel(
    background_tasks: BackgroundTasks,
    desde: date | None = None,
    hasta: date | None = None,
    evento_id: int | None = None,
    empresa_id: int | None = None,
    db: Session = Depends(get_db)
):
    base_query = (
        db.query(models.Voucher)
        .join(models.Asignacion)
        .join(models.FechaEvento)
        .join(models.Evento)
        .join(models.Grupo)
        .join(models.Empresa)
        .filter(models.Voucher.usado == True)
        .filter(models.Voucher.fecha_uso.isnot(None))
    )

    if evento_id:
        base_query = base_query.filter(models.FechaEvento.evento_id == evento_id)

    if empresa_id:
        base_query = base_query.filter(models.Grupo.empresa_id == empresa_id)

    if desde:
        base_query = base_query.filter(func.substr(models.Voucher.fecha_uso, 1, 10) >= desde.isoformat())
    if hasta:
        base_query = base_query.filter(func.substr(models.Voucher.fecha_uso, 1, 10) <= hasta.isoformat())

    base_query = base_query.order_by(models.Voucher.fecha_uso.desc())

    wb = Workbook()
    ws = wb.active
    ws.title = "Vouchers Escaneados"
    ws.append([
        "Fecha escaneo",
        "Hora",
        "Fecha evento",
        "Evento",
        "Tipo",
        "Empresa",
        "Grupo",
        "Estudiantes",
        "Padres",
        "Guias",
        "Total Pax"
    ])

    for voucher in base_query.all():
        asignacion = voucher.asignacion
        if not asignacion or not asignacion.grupo or not asignacion.fecha_evento:
            continue

        grupo = asignacion.grupo
        empresa = grupo.empresa
        fecha_evento = asignacion.fecha_evento
        evento = fecha_evento.evento

        scan_dt = parse_fecha_uso(voucher.fecha_uso)
        scan_fecha = scan_dt.date().isoformat() if scan_dt else None
        scan_hora = scan_dt.strftime("%H:%M:%S") if scan_dt else None
        est_x, pdr_x, gui_x = obtener_desglose_asignacion(asignacion)
        pax_excel = est_x + pdr_x + gui_x
        es_opc_excel = bool(getattr(asignacion, "es_opcional", False))

        ws.append([
            scan_fecha or "",
            scan_hora or "",
            str(fecha_evento.fecha),
            f"{evento.nombre} (OPCIONAL)" if (evento and es_opc_excel) else (evento.nombre if evento else ""),
            evento.tipo if evento else "",
            empresa.nombre if empresa else "",
            grupo.nombre,
            est_x,
            pdr_x,
            gui_x,
            pax_excel
        ])

    filename = f"planilla_vouchers_{datetime.now().strftime('%Y%m%d_%H%M%S')}.xlsx"
    with tempfile.NamedTemporaryFile(delete=False, suffix=".xlsx") as tmp:
        filepath = tmp.name

    wb.save(filepath)
    background_tasks.add_task(_cleanup_file, filepath)

    return FileResponse(
        filepath,
        filename=filename,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    )


# ==========================================================
# CONTROL FORMAL DE CONSUMOS Y VOUCHERS QUEMADOS POR EMPRESA
# ==========================================================

def _resolver_empresas_consumos(codigo_acceso: str, db: Session):
    from sqlalchemy import func as sqlfunc
    codigo_norm = codigo_acceso.strip().lower()
    empresa = db.query(models.Empresa).filter(
        sqlfunc.lower(models.Empresa.codigo_acceso) == codigo_norm
    ).first()

    link_personalizado = None
    empresas = []

    if empresa:
        empresas = [empresa]
    else:
        link_personalizado = db.query(models.LinkPersonalizado).filter(
            sqlfunc.lower(models.LinkPersonalizado.token) == codigo_norm,
            models.LinkPersonalizado.activo == True
        ).first()
        if link_personalizado:
            if not link_personalizado.incluir_vouchers:
                raise HTTPException(403, "Este link personalizado no tiene acceso a los vouchers")
            
            if link_personalizado.empresas_ids:
                if link_personalizado.empresas_ids.strip() == "*":
                    empresas = db.query(models.Empresa).order_by(models.Empresa.nombre.asc()).all()
                else:
                    emp_ids = [int(x.strip()) for x in link_personalizado.empresas_ids.split(",") if x.strip().isdigit()]
                    if emp_ids:
                        empresas = db.query(models.Empresa).filter(models.Empresa.id.in_(emp_ids)).order_by(models.Empresa.nombre.asc()).all()
            if not empresas and link_personalizado.empresa_id:
                emp = db.get(models.Empresa, link_personalizado.empresa_id)
                if emp:
                    empresas = [emp]

    if not empresas:
        raise HTTPException(404, "Código de acceso inválido")

    grupos_permitidos_ids = None
    servicios_permitidos = None
    if link_personalizado:
        if link_personalizado.grupos_permitidos:
            grupos_permitidos_ids = set(int(x.strip()) for x in link_personalizado.grupos_permitidos.split(",") if x.strip().isdigit())
        if link_personalizado.servicios_permitidos:
            servicios_permitidos = set(s.strip().upper() for s in link_personalizado.servicios_permitidos.split(",") if s.strip())

    return empresas, link_personalizado, grupos_permitidos_ids, servicios_permitidos


def _obtener_datos_consumos_empresa(codigo_acceso: str, db: Session):
    empresas, link_personalizado, grupos_permitidos_ids, servicios_permitidos = _resolver_empresas_consumos(codigo_acceso, db)

    vouchers_consumidos = []
    total_pax = 0
    resumen_tipos = {}

    for emp in empresas:
        # 1. Vouchers de Eventos
        query = (
            db.query(models.Voucher)
            .join(models.Asignacion, models.Voucher.asignacion_id == models.Asignacion.id)
            .join(models.Grupo, models.Asignacion.grupo_id == models.Grupo.id)
            .join(models.FechaEvento, models.Asignacion.fecha_evento_id == models.FechaEvento.id)
            .join(models.Evento, models.FechaEvento.evento_id == models.Evento.id)
            .filter(models.Grupo.empresa_id == emp.id)
            .filter(models.Voucher.usado == True)
        )

        for voucher in query.all():
            asig = voucher.asignacion
            if not asig or not asig.fecha_evento or not asig.grupo:
                continue
            
            grupo = asig.grupo
            if grupos_permitidos_ids and grupo.id not in grupos_permitidos_ids:
                continue

            evento = asig.fecha_evento.evento
            tipo_upper = (evento.tipo or "EVENTO").upper()
            if servicios_permitidos and tipo_upper not in servicios_permitidos:
                continue

            scan_dt = parse_fecha_uso(voucher.fecha_uso)
            scan_fecha_str = scan_dt.strftime("%d/%m/%Y") if scan_dt else (voucher.fecha_uso[:10] if voucher.fecha_uso else "-")
            scan_hora_str = scan_dt.strftime("%H:%M:%S") if scan_dt else (voucher.fecha_uso[11:19] if voucher.fecha_uso and len(voucher.fecha_uso) >= 19 else "-")

            est_c, pdr_c, gui_c = obtener_desglose_asignacion(asig)
            pax_val = est_c + pdr_c + gui_c
            es_opc = bool(getattr(asig, "es_opcional", False))

            resumen_tipos[tipo_upper] = resumen_tipos.get(tipo_upper, 0) + pax_val
            total_pax += pax_val

            vouchers_consumidos.append({
                "id": voucher.id,
                "token": voucher.token,
                "token_corto": voucher.token[:8].upper() if voucher.token else "",
                "tipo": "EVENTO",
                "servicio": evento.nombre if evento else "Evento",
                "tipo_servicio": tipo_upper,
                "fecha_evento": str(asig.fecha_evento.fecha) if asig.fecha_evento.fecha else "-",
                "fecha_uso_raw": voucher.fecha_uso or "",
                "scan_fecha": scan_fecha_str,
                "scan_hora": scan_hora_str,
                "scan_timestamp": f"{scan_fecha_str} {scan_hora_str}",
                "empresa": emp.nombre,
                "empresa_id": emp.id,
                "grupo": grupo.nombre,
                "grupo_id": grupo.id,
                "pax": pax_val,
                "estudiantes": est_c,
                "padres": pdr_c,
                "guias": gui_c,
                "es_opcional": es_opc,
                "estado": "VALIDADO EN PUERTA",
            })

        # 2. Vouchers de Comida en Restaurantes
        grupos_a_procesar = emp.grupos
        if grupos_permitidos_ids:
            grupos_a_procesar = [g for g in grupos_a_procesar if g.id in grupos_permitidos_ids]

        for grupo in grupos_a_procesar:
            anotacion = db.query(models.AnotacionGrupo).filter(
                models.AnotacionGrupo.grupo_id == grupo.id
            ).first()
            if not anotacion:
                continue
            for comida in anotacion.comidas:
                if not comida.usado:
                    continue

                v_comida = db.query(models.Voucher).filter(models.Voucher.comida_id == comida.id).first()
                token_val = comida.token or (v_comida.token if v_comida else "")
                fecha_uso_val = comida.fecha_uso or (v_comida.fecha_uso if v_comida else None)

                scan_dt = parse_fecha_uso(fecha_uso_val)
                scan_fecha_str = scan_dt.strftime("%d/%m/%Y") if scan_dt else (fecha_uso_val[:10] if fecha_uso_val else "-")
                scan_hora_str = scan_dt.strftime("%H:%M:%S") if scan_dt else (fecha_uso_val[11:19] if fecha_uso_val and len(fecha_uso_val) >= 19 else "-")

                pax_comida = comida.cant_pax or (grupo.cantidad_estudiantes or 0)
                resumen_tipos["COMIDA"] = resumen_tipos.get("COMIDA", 0) + pax_comida
                total_pax += pax_comida

                vouchers_consumidos.append({
                    "id": v_comida.id if v_comida else comida.id,
                    "token": token_val,
                    "token_corto": token_val[:8].upper() if token_val else "",
                    "tipo": "COMIDA",
                    "servicio": f"Comida ({comida.tipo_comida.capitalize()}) - {comida.lugar or 'Restaurante'}",
                    "tipo_servicio": "COMIDA",
                    "fecha_evento": str(comida.fecha) if comida.fecha else "-",
                    "fecha_uso_raw": fecha_uso_val or "",
                    "scan_fecha": scan_fecha_str,
                    "scan_hora": scan_hora_str,
                    "scan_timestamp": f"{scan_fecha_str} {scan_hora_str}",
                    "empresa": emp.nombre,
                    "empresa_id": emp.id,
                    "grupo": grupo.nombre,
                    "grupo_id": grupo.id,
                    "pax": pax_comida,
                    "estudiantes": pax_comida,
                    "padres": 0,
                    "guias": 0,
                    "es_opcional": False,
                    "estado": "VALIDADO EN RESTAURANTE",
                })

    # Ordenar por fecha y hora de quema descendente (los más recientes primero)
    vouchers_consumidos.sort(key=lambda x: x["fecha_uso_raw"] or "", reverse=True)

    nombre_display = empresas[0].nombre if len(empresas) == 1 else (
        "Todas las empresas" if (link_personalizado and link_personalizado.empresas_ids == "*")
        else f"{len(empresas)} Empresas"
    )

    return {
        "empresa": nombre_display,
        "empresa_id": empresas[0].id if len(empresas) == 1 else None,
        "codigo_acceso": codigo_acceso,
        "fecha_emision": datetime.now(BALNEARIO_TZ).strftime("%d/%m/%Y %H:%M:%S"),
        "total_vouchers": len(vouchers_consumidos),
        "total_pax": total_pax,
        "resumen_tipos": resumen_tipos,
        "consumos": vouchers_consumidos
    }


@router.get("/empresa/{codigo_acceso}/consumos")
def consumos_empresa_publico(codigo_acceso: str, db: Session = Depends(get_db)):
    """Devuelve el historial formal de vouchers ya quemados para una empresa, accesible mediante su código público."""
    return _obtener_datos_consumos_empresa(codigo_acceso, db)


@router.get("/empresa/{codigo_acceso}/consumos/excel")
def exportar_consumos_empresa_excel(
    codigo_acceso: str,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db)
):
    """Genera planilla Excel con el reporte formal de vouchers quemados para la empresa."""
    from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
    from openpyxl.utils import get_column_letter

    data = _obtener_datos_consumos_empresa(codigo_acceso, db)

    wb = Workbook()
    ws = wb.active
    ws.title = "Control de Consumos"
    ws.views.sheetView[0].showGridLines = True

    # Estilos
    font_titulo = Font(name="Calibri", size=14, bold=True, color="1E293B")
    font_subtitulo = Font(name="Calibri", size=11, bold=True, color="475569")
    font_header = Font(name="Calibri", size=11, bold=True, color="FFFFFF")
    font_data = Font(name="Calibri", size=10, color="0F172A")
    font_bold = Font(name="Calibri", size=10, bold=True, color="0F172A")
    font_token = Font(name="Consolas", size=9, color="334155")
    font_estado = Font(name="Calibri", size=9, bold=True, color="15803D")

    fill_header = PatternFill(start_color="1E293B", end_color="1E293B", fill_type="solid")
    fill_zebra = PatternFill(start_color="F8FAFC", end_color="F8FAFC", fill_type="solid")
    fill_total = PatternFill(start_color="E2E8F0", end_color="E2E8F0", fill_type="solid")

    thin_border_side = Side(border_style="thin", color="CBD5E1")
    border_cell = Border(left=thin_border_side, right=thin_border_side, top=thin_border_side, bottom=thin_border_side)
    thick_top = Border(top=Side(border_style="medium", color="1E293B"), bottom=Side(border_style="double", color="1E293B"))

    align_center = Alignment(horizontal="center", vertical="center")
    align_left = Alignment(horizontal="left", vertical="center")
    align_right = Alignment(horizontal="right", vertical="center")

    # Encabezado formal del reporte
    ws["A1"] = "CONTROL FORMAL DE CONSUMOS Y VOUCHERS QUEMADOS"
    ws["A1"].font = font_titulo

    ws["A2"] = f"Empresa: {data['empresa']}"
    ws["A2"].font = font_subtitulo

    ws["A3"] = f"Fecha de Emisión: {data['fecha_emision']} hs  |  Total Vouchers: {data['total_vouchers']}  |  Total PAX: {data['total_pax']}"
    ws["A3"].font = Font(name="Calibri", size=10, italic=True, color="64748B")

    # Espacio
    row_idx = 5
    headers = [
        "N°",
        "Fecha de Quema",
        "Hora Exacta",
        "Servicio / Evento",
        "Tipo",
        "Fecha Programada",
        "Grupo / Colegio",
        "PAX Total",
        "Estudiantes",
        "Padres",
        "Guías",
        "Token / Código QR",
        "Estado"
    ]

    for col_idx, h in enumerate(headers, start=1):
        cell = ws.cell(row=row_idx, column=col_idx, value=h)
        cell.font = font_header
        cell.fill = fill_header
        cell.alignment = align_center
        cell.border = border_cell

    ws.row_dimensions[row_idx].height = 26

    # Datos
    for i, item in enumerate(data["consumos"], start=1):
        row_idx += 1
        ws.row_dimensions[row_idx].height = 20
        use_zebra = (i % 2 == 0)

        row_values = [
            (i, align_center, font_data),
            (item["scan_fecha"], align_center, font_data),
            (item["scan_hora"], align_center, font_bold),
            (item["servicio"], align_left, font_data),
            (item["tipo_servicio"], align_center, font_data),
            (item["fecha_evento"], align_center, font_data),
            (item["grupo"], align_left, font_data),
            (item["pax"], align_right, font_bold),
            (item["estudiantes"], align_right, font_data),
            (item["padres"], align_right, font_data),
            (item["guias"], align_right, font_data),
            (item["token_corto"] or item["token"][:8], align_center, font_token),
            (item["estado"], align_center, font_estado),
        ]

        for col_idx, (val, alignment, font_style) in enumerate(row_values, start=1):
            cell = ws.cell(row=row_idx, column=col_idx, value=val)
            cell.font = font_style
            cell.alignment = alignment
            cell.border = border_cell
            if use_zebra:
                cell.fill = fill_zebra

    # Fila de totales
    row_idx += 1
    ws.row_dimensions[row_idx].height = 24
    ws.cell(row=row_idx, column=1, value="")
    total_label_cell = ws.cell(row=row_idx, column=4, value="TOTALES")
    total_label_cell.font = Font(name="Calibri", size=11, bold=True, color="0F172A")
    total_label_cell.alignment = align_left

    pax_total_cell = ws.cell(row=row_idx, column=8, value=data["total_pax"])
    pax_total_cell.font = Font(name="Calibri", size=11, bold=True, color="0F172A")
    pax_total_cell.alignment = align_right

    for c in range(1, len(headers) + 1):
        cell = ws.cell(row=row_idx, column=c)
        cell.fill = fill_total
        cell.border = thick_top

    # Ajustar anchos automáticos
    for col in ws.columns:
        col_letter = get_column_letter(col[0].column)
        max_len = 0
        for cell in col:
            val_str = str(cell.value or "")
            if cell.row < 5:
                continue
            max_len = max(max_len, len(val_str))
        ws.column_dimensions[col_letter].width = max(max_len + 4, 12)

    emp_slug = "".join(c for c in data["empresa"] if c.isalnum() or c in ("-", "_")).strip() or "Empresa"
    filename = f"Control_Consumos_{emp_slug}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.xlsx"

    with tempfile.NamedTemporaryFile(delete=False, suffix=".xlsx") as tmp:
        filepath = tmp.name

    wb.save(filepath)
    background_tasks.add_task(_cleanup_file, filepath)

    return FileResponse(
        filepath,
        filename=filename,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    )

