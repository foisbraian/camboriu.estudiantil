from collections import defaultdict
from datetime import date, datetime, timedelta, timezone
import secrets
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session, joinedload

from database import get_db
import models
import schemas

router = APIRouter(prefix="/quinta-comida", tags=["Quinta Comida"])

TZ_OPERATIVO = timezone(timedelta(hours=-3))


def _hoy_operativo() -> date:
    return datetime.now(TZ_OPERATIVO).date()


def _ahora_iso() -> str:
    return datetime.now(TZ_OPERATIVO).isoformat(timespec="seconds")


def _clean_str(value: Optional[str]) -> Optional[str]:
    if value is None:
        return None
    cleaned = value.strip()
    return cleaned if cleaned else None


def _get_or_create_default_link(db: Session) -> models.LinkQuintaComida:
    link = (
        db.query(models.LinkQuintaComida)
        .order_by(models.LinkQuintaComida.id.asc())
        .first()
    )
    if not link:
        token = secrets.token_urlsafe(12)
        while (
            db.query(models.LinkQuintaComida)
            .filter(models.LinkQuintaComida.token == token)
            .first()
        ):
            token = secrets.token_urlsafe(12)
        now = _ahora_iso()
        link = models.LinkQuintaComida(
            token=token,
            nombre="Proveedores Quinta Comida",
            activo=True,
            creado_en=now,
            actualizado_en=now,
        )
        db.add(link)
        db.commit()
        db.refresh(link)
    return link


def _cargar_grupos_quinta_comida(db: Session) -> list[models.Grupo]:
    return (
        db.query(models.Grupo)
        .filter(models.Grupo.quinta_comida_acceso == True)  # noqa: E712
        .options(
            joinedload(models.Grupo.empresa),
            joinedload(models.Grupo.anotacion).joinedload(models.AnotacionGrupo.hoteles),
            joinedload(models.Grupo.asignaciones)
            .joinedload(models.Asignacion.fecha_evento)
            .joinedload(models.FechaEvento.evento),
        )
        .all()
    )


def _cargar_reservas_por_empresa(
    db: Session, empresa_ids: set[int]
) -> dict[int, list[models.ReservaHotel]]:
    mapa: dict[int, list[models.ReservaHotel]] = defaultdict(list)
    if not empresa_ids:
        return mapa
    reservas = (
        db.query(models.ReservaHotel)
        .filter(models.ReservaHotel.empresa_id.in_(empresa_ids))
        .options(joinedload(models.ReservaHotel.hotel))
        .all()
    )
    for r in reservas:
        mapa[r.empresa_id].append(r)
    return mapa


def _cargar_horarios_empresa(
    db: Session, empresa_ids: set[int]
) -> dict[tuple[int, int], models.HorarioEmpresa]:
    mapa: dict[tuple[int, int], models.HorarioEmpresa] = {}
    if not empresa_ids:
        return mapa
    horarios = (
        db.query(models.HorarioEmpresa)
        .filter(models.HorarioEmpresa.empresa_id.in_(empresa_ids))
        .all()
    )
    for h in horarios:
        mapa[(h.empresa_id, h.fecha_evento_id)] = h
    return mapa


def _grupo_activo_en_fecha(grupo: models.Grupo, target: date) -> bool:
    if not grupo.fecha_entrada or not grupo.fecha_salida:
        return False
    return grupo.fecha_entrada <= target < grupo.fecha_salida


def _obtener_hoteles_grupo(
    grupo: models.Grupo,
    reservas_por_empresa: dict[int, list[models.ReservaHotel]],
    target_date: Optional[date] = None,
) -> list[dict]:
    hoteles_out: list[dict] = []

    segmentos = (
        list(grupo.anotacion.hoteles)
        if grupo.anotacion and grupo.anotacion.hoteles
        else []
    )
    if segmentos:
        candidatos = segmentos
        if target_date is not None:
            filtrados = [
                s
                for s in segmentos
                if (not s.fecha_ingreso or s.fecha_ingreso <= target_date)
                and (not s.fecha_salida or target_date < s.fecha_salida)
            ]
            if filtrados:
                candidatos = filtrados
        for s in candidatos:
            hoteles_out.append(
                {
                    "hotel_nombre": s.hotel_nombre,
                    "cant_pax": s.cant_pax,
                    "fecha_ingreso": s.fecha_ingreso.isoformat() if s.fecha_ingreso else None,
                    "fecha_salida": s.fecha_salida.isoformat() if s.fecha_salida else None,
                    "notas": _clean_str(s.notas),
                    "origen": "grupo",
                }
            )
        return hoteles_out

    # Fallback a reservas de hotelería de la empresa que se superpongan con la fecha o estadía
    reservas = reservas_por_empresa.get(grupo.empresa_id, [])
    vistos: set[tuple[str, Optional[date], Optional[date]]] = set()
    for r in reservas:
        if not r.hotel or not r.fecha_ingreso or not r.fecha_salida:
            continue
        if target_date is not None:
            coincide = r.fecha_ingreso <= target_date < r.fecha_salida
        else:
            coincide = bool(
                grupo.fecha_entrada
                and grupo.fecha_salida
                and r.fecha_ingreso < grupo.fecha_salida
                and r.fecha_salida > grupo.fecha_entrada
            )
        if not coincide:
            continue
        clave = (r.hotel.nombre.strip().lower(), r.fecha_ingreso, r.fecha_salida)
        if clave in vistos:
            continue
        vistos.add(clave)
        hoteles_out.append(
            {
                "hotel_nombre": r.hotel.nombre,
                "cant_pax": None,
                "fecha_ingreso": r.fecha_ingreso.isoformat(),
                "fecha_salida": r.fecha_salida.isoformat(),
                "notas": None,
                "origen": "empresa",
            }
        )
    return hoteles_out


def _calcular_contacto(grupo: models.Grupo) -> tuple[Optional[str], Optional[str], Optional[str]]:
    contacto_grupo = _clean_str(grupo.contacto_grupo)
    contacto_empresa = _clean_str(grupo.empresa.numero_contacto if grupo.empresa else None)
    if contacto_grupo:
        return contacto_grupo, "grupo", contacto_empresa
    if contacto_empresa:
        return contacto_empresa, "empresa", contacto_empresa
    return None, None, None


def _serializar_asignacion(
    asig: models.Asignacion,
    grupo: models.Grupo,
    horarios_empresa: dict[tuple[int, int], models.HorarioEmpresa],
) -> dict:
    fe = asig.fecha_evento
    ev = fe.evento if fe else None
    hz = horarios_empresa.get((grupo.empresa_id, fe.id)) if fe else None
    horario = _clean_str(hz.horario) if hz and hz.horario else _clean_str(fe.horario if fe else None)

    est_asig = asig.estudiantes_asignados
    pad_asig = asig.padres_asignados
    gui_asig = asig.guias_asignados
    if asig.pax_asignados is not None:
        pax_asig = asig.pax_asignados
    elif est_asig is not None or pad_asig is not None or gui_asig is not None:
        pax_asig = (est_asig or 0) + (pad_asig or 0) + (gui_asig or 0)
    else:
        pax_asig = grupo.cantidad_pax

    return {
        "asignacion_id": asig.id,
        "fecha": fe.fecha.isoformat() if fe and fe.fecha else None,
        "tipo": (ev.tipo or "").upper() if ev else "OTRO",
        "nombre": ev.nombre if ev else "Evento",
        "horario": horario,
        "horario_nota": _clean_str(hz.nota) if hz else None,
        "con_alcohol": bool(fe.con_alcohol) if fe else False,
        "es_mix": bool(getattr(fe, "es_mix_evento", False)) if fe else False,
        "es_opcional": bool(getattr(asig, "es_opcional", False)),
        "complejo": _clean_str(ev.complejo) if ev else None,
        "ubicacion": _clean_str(ev.ubicacion) if ev else None,
        "maps_url": _clean_str(ev.maps_url) if ev else None,
        "pax_asignados": pax_asig,
    }


def _serializar_grupo_dia(
    grupo: models.Grupo,
    target_date: date,
    reservas_por_empresa: dict[int, list[models.ReservaHotel]],
    horarios_empresa: dict[tuple[int, int], models.HorarioEmpresa],
) -> dict:
    estudiantes = int(grupo.cantidad_estudiantes or 0)
    padres = int(grupo.cantidad_padres or 0)
    staff = int(grupo.cantidad_guias or 0)
    total_pax = estudiantes + padres + staff
    celiacos = int(grupo.cantidad_celiacos or 0)
    restricciones = _clean_str(grupo.restricciones_alimentarias)
    notas = _clean_str(grupo.notas_quinta_comida)
    contacto, contacto_origen, empresa_contacto = _calcular_contacto(grupo)

    discos_hoy = []
    otras_hoy = []
    for asig in grupo.asignaciones or []:
        fe = asig.fecha_evento
        if not fe or fe.fecha != target_date or not fe.evento:
            continue
        item = _serializar_asignacion(asig, grupo, horarios_empresa)
        if item["tipo"] == "DISCO":
            discos_hoy.append(item)
        else:
            otras_hoy.append(item)

    discos_hoy.sort(key=lambda x: (x["nombre"] or "").lower())
    otras_hoy.sort(key=lambda x: (x["tipo"], (x["nombre"] or "").lower()))

    noches = (grupo.fecha_salida - grupo.fecha_entrada).days if grupo.fecha_entrada and grupo.fecha_salida else 0
    dia_estadia = (target_date - grupo.fecha_entrada).days + 1 if grupo.fecha_entrada else 1

    return {
        "id": grupo.id,
        "nombre": grupo.nombre,
        "empresa_id": grupo.empresa_id,
        "empresa_nombre": grupo.empresa.nombre if grupo.empresa else "Sin empresa",
        "fecha_entrada": grupo.fecha_entrada.isoformat() if grupo.fecha_entrada else None,
        "fecha_salida": grupo.fecha_salida.isoformat() if grupo.fecha_salida else None,
        "dia_estadia": dia_estadia,
        "noches_totales": max(noches, 1),
        "es_primer_dia": target_date == grupo.fecha_entrada,
        "es_ultima_noche": bool(grupo.fecha_salida and target_date == (grupo.fecha_salida - timedelta(days=1))),
        "estudiantes": estudiantes,
        "padres": padres,
        "staff": staff,
        "total_pax": total_pax,
        "pagantes_quinta": grupo.pagantes_finales_quinta_comida,
        "permite_alcohol": bool(grupo.permite_alcohol),
        "es_mix_grupo": bool(getattr(grupo, "es_mix_grupo", False)),
        "cantidad_celiacos": celiacos,
        "restricciones_alimentarias": restricciones,
        "tiene_restriccion": bool(celiacos > 0 or restricciones),
        "notas_quinta_comida": notas,
        "contacto": contacto,
        "contacto_origen": contacto_origen,
        "empresa_numero_contacto": empresa_contacto,
        "hoteles": _obtener_hoteles_grupo(grupo, reservas_por_empresa, target_date),
        "discos_hoy": discos_hoy,
        "otras_actividades_hoy": otras_hoy,
    }


def _serializar_grupo_agenda(
    grupo: models.Grupo,
    hoy: date,
    reservas_por_empresa: dict[int, list[models.ReservaHotel]],
    horarios_empresa: dict[tuple[int, int], models.HorarioEmpresa],
) -> dict:
    estudiantes = int(grupo.cantidad_estudiantes or 0)
    padres = int(grupo.cantidad_padres or 0)
    staff = int(grupo.cantidad_guias or 0)
    total_pax = estudiantes + padres + staff
    celiacos = int(grupo.cantidad_celiacos or 0)
    restricciones = _clean_str(grupo.restricciones_alimentarias)
    contacto, contacto_origen, empresa_contacto = _calcular_contacto(grupo)

    if grupo.fecha_entrada and grupo.fecha_salida:
        if grupo.fecha_entrada <= hoy < grupo.fecha_salida:
            estado = "activa_hoy"
        elif hoy < grupo.fecha_entrada:
            estado = "proxima"
        else:
            estado = "finalizada"
    else:
        estado = "proxima"

    discos_programadas = []
    for asig in grupo.asignaciones or []:
        fe = asig.fecha_evento
        if not fe or not fe.evento or (fe.evento.tipo or "").upper() != "DISCO":
            continue
        item = _serializar_asignacion(asig, grupo, horarios_empresa)
        discos_programadas.append(
            {
                "fecha": item["fecha"],
                "nombre": item["nombre"],
                "horario": item["horario"],
                "es_opcional": item["es_opcional"],
            }
        )
    discos_programadas.sort(key=lambda x: x["fecha"] or "")

    return {
        "id": grupo.id,
        "nombre": grupo.nombre,
        "empresa_id": grupo.empresa_id,
        "empresa_nombre": grupo.empresa.nombre if grupo.empresa else "Sin empresa",
        "fecha_entrada": grupo.fecha_entrada.isoformat() if grupo.fecha_entrada else None,
        "fecha_salida": grupo.fecha_salida.isoformat() if grupo.fecha_salida else None,
        "estado": estado,
        "estudiantes": estudiantes,
        "padres": padres,
        "staff": staff,
        "total_pax": total_pax,
        "pagantes_quinta": grupo.pagantes_finales_quinta_comida,
        "permite_alcohol": bool(grupo.permite_alcohol),
        "es_mix_grupo": bool(getattr(grupo, "es_mix_grupo", False)),
        "cantidad_celiacos": celiacos,
        "restricciones_alimentarias": restricciones,
        "tiene_restriccion": bool(celiacos > 0 or restricciones),
        "notas_quinta_comida": _clean_str(grupo.notas_quinta_comida),
        "contacto": contacto,
        "contacto_origen": contacto_origen,
        "contacto_grupo": _clean_str(grupo.contacto_grupo),
        "empresa_numero_contacto": empresa_contacto,
        "hoteles": _obtener_hoteles_grupo(grupo, reservas_por_empresa, None),
        "discos_programadas": discos_programadas,
    }


# ─────────────────────────────────────────────────────────
# ENDPOINTS ADMIN (Gestión del link y carga rápida)
# ─────────────────────────────────────────────────────────

@router.get("/link", response_model=schemas.LinkQuintaComidaOut)
def obtener_link_quinta_comida(db: Session = Depends(get_db)):
    return _get_or_create_default_link(db)


@router.put("/link", response_model=schemas.LinkQuintaComidaOut)
def actualizar_link_quinta_comida(
    data: schemas.LinkQuintaComidaUpdate,
    db: Session = Depends(get_db),
):
    link = _get_or_create_default_link(db)
    if data.nombre is not None:
        nombre = data.nombre.strip()
        if not nombre:
            raise HTTPException(400, "El nombre del link no puede estar vacío")
        link.nombre = nombre
    if data.activo is not None:
        link.activo = data.activo
    link.actualizado_en = _ahora_iso()
    db.commit()
    db.refresh(link)
    return link


@router.post("/link/regenerar", response_model=schemas.LinkQuintaComidaOut)
def regenerar_link_quinta_comida(db: Session = Depends(get_db)):
    link = _get_or_create_default_link(db)
    token = secrets.token_urlsafe(12)
    while (
        db.query(models.LinkQuintaComida)
        .filter(models.LinkQuintaComida.token == token)
        .first()
    ):
        token = secrets.token_urlsafe(12)
    link.token = token
    link.actualizado_en = _ahora_iso()
    db.commit()
    db.refresh(link)
    return link


@router.get("/admin/grupos")
def listar_grupos_quinta_comida_admin(db: Session = Depends(get_db)):
    hoy = _hoy_operativo()
    grupos = _cargar_grupos_quinta_comida(db)
    empresa_ids = {g.empresa_id for g in grupos if g.empresa_id}
    reservas_map = _cargar_reservas_por_empresa(db, empresa_ids)
    horarios_map = _cargar_horarios_empresa(db, empresa_ids)

    items = [
        _serializar_grupo_agenda(g, hoy, reservas_map, horarios_map)
        for g in grupos
    ]
    orden_estado = {"activa_hoy": 0, "proxima": 1, "finalizada": 2}
    items.sort(
        key=lambda x: (
            orden_estado.get(x["estado"], 9),
            x["fecha_entrada"] or "9999-99-99",
            x["empresa_nombre"].lower(),
            x["nombre"].lower(),
        )
    )

    return {
        "hoy": hoy.isoformat(),
        "total_grupos": len(items),
        "activos_hoy": sum(1 for x in items if x["estado"] == "activa_hoy"),
        "proximos": sum(1 for x in items if x["estado"] == "proxima"),
        "sin_contacto": sum(1 for x in items if not x["contacto"]),
        "sin_hotel": sum(1 for x in items if not x["hoteles"]),
        "con_restricciones": sum(1 for x in items if x["tiene_restriccion"]),
        "grupos": items,
    }


@router.patch("/admin/grupos/{grupo_id}")
def actualizar_datos_quinta_comida_grupo(
    grupo_id: int,
    data: schemas.QuintaComidaGrupoUpdate,
    db: Session = Depends(get_db),
):
    grupo = (
        db.query(models.Grupo)
        .options(
            joinedload(models.Grupo.empresa),
            joinedload(models.Grupo.anotacion).joinedload(models.AnotacionGrupo.hoteles),
            joinedload(models.Grupo.asignaciones)
            .joinedload(models.Asignacion.fecha_evento)
            .joinedload(models.FechaEvento.evento),
        )
        .filter(models.Grupo.id == grupo_id)
        .first()
    )
    if not grupo:
        raise HTTPException(404, "Grupo no encontrado")

    campos = data.model_fields_set
    if "cantidad_celiacos" in campos:
        val = data.cantidad_celiacos or 0
        if val < 0:
            raise HTTPException(400, "La cantidad de celíacos no puede ser negativa")
        grupo.cantidad_celiacos = val
    if "restricciones_alimentarias" in campos:
        grupo.restricciones_alimentarias = _clean_str(data.restricciones_alimentarias)
    if "notas_quinta_comida" in campos:
        grupo.notas_quinta_comida = _clean_str(data.notas_quinta_comida)
    if "contacto_grupo" in campos:
        grupo.contacto_grupo = _clean_str(data.contacto_grupo)
    if "pagantes_finales_quinta_comida" in campos:
        grupo.pagantes_finales_quinta_comida = data.pagantes_finales_quinta_comida
    if "empresa_numero_contacto" in campos and grupo.empresa:
        grupo.empresa.numero_contacto = _clean_str(data.empresa_numero_contacto)

    db.commit()
    db.refresh(grupo)

    hoy = _hoy_operativo()
    reservas_map = _cargar_reservas_por_empresa(db, {grupo.empresa_id} if grupo.empresa_id else set())
    horarios_map = _cargar_horarios_empresa(db, {grupo.empresa_id} if grupo.empresa_id else set())
    return _serializar_grupo_agenda(grupo, hoy, reservas_map, horarios_map)


# ─────────────────────────────────────────────────────────
# ENDPOINT PÚBLICO (Link especial para proveedores)
# ─────────────────────────────────────────────────────────

@router.get("/publico/{token}")
def vista_publica_quinta_comida(
    token: str,
    fecha: Optional[date] = Query(None, description="Fecha seleccionada (YYYY-MM-DD)"),
    incluir_pasadas: bool = Query(False, description="Incluir empresas ya finalizadas en el listado"),
    dias_atras: int = Query(3, ge=0, le=30),
    dias_adelante: int = Query(14, ge=1, le=60),
    db: Session = Depends(get_db),
):
    link = (
        db.query(models.LinkQuintaComida)
        .filter(models.LinkQuintaComida.token == token)
        .first()
    )
    if not link:
        raise HTTPException(404, "Link no encontrado o inválido")
    if not link.activo:
        raise HTTPException(403, "Este link se encuentra temporalmente desactivado")

    hoy = _hoy_operativo()
    target_date = fecha or hoy

    grupos = _cargar_grupos_quinta_comida(db)
    empresa_ids = {g.empresa_id for g in grupos if g.empresa_id}
    reservas_map = _cargar_reservas_por_empresa(db, empresa_ids)
    horarios_map = _cargar_horarios_empresa(db, empresa_ids)

    # ── Grupos activos en la fecha seleccionada ──
    grupos_dia = [g for g in grupos if _grupo_activo_en_fecha(g, target_date)]
    grupos_serializados = [
        _serializar_grupo_dia(g, target_date, reservas_map, horarios_map)
        for g in grupos_dia
    ]

    # Agrupar por empresa
    por_empresa: dict[int, dict] = {}
    discotecas_counter: dict[str, dict] = {}
    for g_data in grupos_serializados:
        eid = g_data["empresa_id"]
        if eid not in por_empresa:
            por_empresa[eid] = {
                "empresa_id": eid,
                "empresa_nombre": g_data["empresa_nombre"],
                "numero_contacto": g_data["contacto"] or g_data["empresa_numero_contacto"],
                "empresa_numero_contacto": g_data["empresa_numero_contacto"],
                "totales": {
                    "pax": 0,
                    "estudiantes": 0,
                    "padres": 0,
                    "staff": 0,
                    "celiacos": 0,
                    "pagantes_quinta": 0,
                    "tiene_pagantes_especificos": False,
                },
                "tiene_restriccion": False,
                "grupos": [],
            }
        emp_bucket = por_empresa[eid]
        emp_bucket["grupos"].append(g_data)
        emp_bucket["totales"]["pax"] += g_data["total_pax"]
        emp_bucket["totales"]["estudiantes"] += g_data["estudiantes"]
        emp_bucket["totales"]["padres"] += g_data["padres"]
        emp_bucket["totales"]["staff"] += g_data["staff"]
        emp_bucket["totales"]["celiacos"] += g_data["cantidad_celiacos"]
        emp_bucket["totales"]["pagantes_quinta"] += (
            g_data["pagantes_quinta"] if g_data["pagantes_quinta"] is not None else g_data["total_pax"]
        )
        if g_data["pagantes_quinta"] is not None:
            emp_bucket["totales"]["tiene_pagantes_especificos"] = True
        if g_data["tiene_restriccion"]:
            emp_bucket["tiene_restriccion"] = True
        if not emp_bucket["numero_contacto"] and g_data["contacto"]:
            emp_bucket["numero_contacto"] = g_data["contacto"]

        for d in g_data["discos_hoy"]:
            key = d["nombre"].strip().lower()
            if key not in discotecas_counter:
                discotecas_counter[key] = {
                    "nombre": d["nombre"],
                    "horario": d["horario"],
                    "grupos": 0,
                    "pax": 0,
                }
            discotecas_counter[key]["grupos"] += 1
            discotecas_counter[key]["pax"] += (
                d["pax_asignados"] if d["pax_asignados"] is not None else g_data["total_pax"]
            )

    empresas_dia = list(por_empresa.values())
    for emp_bucket in empresas_dia:
        emp_bucket["grupos"].sort(key=lambda x: (x["nombre"] or "").lower())
        # Resúmenes rápidos a nivel empresa
        hoteles_vistos = []
        discos_vistos = []
        for gd in emp_bucket["grupos"]:
            for h in gd["hoteles"]:
                if h["hotel_nombre"] not in hoteles_vistos:
                    hoteles_vistos.append(h["hotel_nombre"])
            for d in gd["discos_hoy"]:
                if d["nombre"] not in discos_vistos:
                    discos_vistos.append(d["nombre"])
        emp_bucket["hoteles_resumen"] = hoteles_vistos
        emp_bucket["discos_resumen"] = discos_vistos

    empresas_dia.sort(key=lambda x: (x["empresa_nombre"] or "").lower())

    discotecas_hoy = sorted(
        discotecas_counter.values(),
        key=lambda x: (-x["pax"], x["nombre"].lower()),
    )

    resumen_dia = {
        "total_pax": sum(g["total_pax"] for g in grupos_serializados),
        "total_estudiantes": sum(g["estudiantes"] for g in grupos_serializados),
        "total_padres": sum(g["padres"] for g in grupos_serializados),
        "total_staff": sum(g["staff"] for g in grupos_serializados),
        "total_celiacos": sum(g["cantidad_celiacos"] for g in grupos_serializados),
        "grupos_con_restricciones": sum(1 for g in grupos_serializados if g["tiene_restriccion"]),
        "total_empresas": len(empresas_dia),
        "total_grupos": len(grupos_serializados),
        "discotecas_hoy": discotecas_hoy,
    }

    # ── Tira de días (agenda rápida alrededor de la fecha seleccionada) ──
    agenda_dias = []
    inicio_tira = target_date - timedelta(days=dias_atras)
    fin_tira = target_date + timedelta(days=dias_adelante)
    cursor = inicio_tira
    while cursor <= fin_tira:
        activos = [g for g in grupos if _grupo_activo_en_fecha(g, cursor)]
        emp_set = {g.empresa_id for g in activos}
        agenda_dias.append(
            {
                "fecha": cursor.isoformat(),
                "es_hoy": cursor == hoy,
                "total_empresas": len(emp_set),
                "total_grupos": len(activos),
                "total_pax": sum(int(g.cantidad_pax or 0) for g in activos),
                "total_celiacos": sum(int(g.cantidad_celiacos or 0) for g in activos),
                "tiene_restricciones": any(
                    bool((g.cantidad_celiacos or 0) > 0 or _clean_str(g.restricciones_alimentarias))
                    for g in activos
                ),
            }
        )
        cursor += timedelta(days=1)

    # ── Listado por empresa (próximas y activas, opcional pasadas) ──
    agenda_grupos = [
        _serializar_grupo_agenda(g, hoy, reservas_map, horarios_map)
        for g in grupos
        if incluir_pasadas or (g.fecha_salida and g.fecha_salida >= hoy)
    ]
    orden_estado = {"activa_hoy": 0, "proxima": 1, "finalizada": 2}
    agenda_grupos.sort(
        key=lambda x: (
            orden_estado.get(x["estado"], 9),
            x["fecha_entrada"] or "9999-99-99",
            x["empresa_nombre"].lower(),
            x["nombre"].lower(),
        )
    )

    return {
        "link_nombre": link.nombre,
        "actualizado_en": _ahora_iso(),
        "hoy": hoy.isoformat(),
        "fecha_seleccionada": target_date.isoformat(),
        "resumen_dia": resumen_dia,
        "empresas_dia": empresas_dia,
        "agenda_dias": agenda_dias,
        "proximas_empresas": agenda_grupos,
    }
