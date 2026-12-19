from notifications_service import notify_role, format_fecha_humana, format_fecha_iso
"""Rutas del calendario."""
# pyright: reportGeneralTypeIssues=false

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from sqlalchemy import func
from database import get_db
import models
from datetime import timedelta, date
import math
from pydantic import BaseModel
from typing import Optional, Any, cast
from collections import defaultdict

router = APIRouter(prefix="/calendario", tags=["Calendario"])


def asignacion_valida_en_fecha(asig, fecha, evento=None) -> bool:
    """Verifica que una asignación corresponda a la estadía del grupo.
    Solo se permite fecha == grupo.fecha_salida si es Zacarías y el grupo tiene zacarias_ultimo_dia activo.
    """
    if not asig.grupo or not asig.grupo.fecha_entrada or not asig.grupo.fecha_salida:
        return False
    g = asig.grupo
    if g.fecha_entrada <= fecha < g.fecha_salida:
        return True
    tipo = (getattr(evento, "tipo", None) or "").upper() if evento else (
        (asig.fecha_evento.evento.tipo.upper()) if (asig.fecha_evento and asig.fecha_evento.evento) else ""
    )
    if tipo == "ZACARIAS" and bool(getattr(g, "zacarias_ultimo_dia", False)) and fecha == g.fecha_salida:
        return True
    return False


# =========================================================
# SCHEMAS
# =========================================================

class AsignarEventoBody(BaseModel):
    evento_id: Optional[int] = None
    fecha: date
    fecha_evento_id: Optional[int] = None
    es_opcional: bool = False
    horario: Optional[str] = None
    pax_opcional: Optional[int] = None
    pax_opcional_estudiantes: Optional[int] = None
    pax_opcional_padres: Optional[int] = None
    pax_opcional_guias: Optional[int] = None


class EditarAsignacionBody(BaseModel):
    es_opcional: bool
    pax_opcional: Optional[int] = None  # Cantidad de PAX que compraron el servicio opcional
    pax_opcional_estudiantes: Optional[int] = None
    pax_opcional_padres: Optional[int] = None
    pax_opcional_guias: Optional[int] = None


def _extraer_desglose_opcional(asignacion, grupo, tipo_asig: str, campo_pax: Optional[str] = None):
    """Retorna (est, pdr, gui, total, tiene_desglose) para una asignación opcional."""
    a_est = getattr(asignacion, "estudiantes_asignados", None)
    a_pdr = getattr(asignacion, "padres_asignados", None)
    a_gui = getattr(asignacion, "guias_asignados", None)
    if a_est is not None or a_pdr is not None or a_gui is not None:
        est = max(0, int(a_est or 0))
        pdr = max(0, int(a_pdr or 0))
        gui = max(0, int(a_gui or 0))
        return est, pdr, gui, (est + pdr + gui), True

    if tipo_asig == "DISCO" and grupo is not None:
        g_est = getattr(grupo, "disco_opcional_estudiantes", None)
        g_pdr = getattr(grupo, "disco_opcional_padres", None)
        g_gui = getattr(grupo, "disco_opcional_guias", None)
        if g_est is not None or g_pdr is not None or g_gui is not None:
            est = max(0, int(g_est or 0))
            pdr = max(0, int(g_pdr or 0))
            gui = max(0, int(g_gui or 0))
            return est, pdr, gui, (est + pdr + gui), True

    pax = getattr(asignacion, "pax_asignados", None)
    if pax is None and grupo is not None and campo_pax:
        pax = getattr(grupo, campo_pax, None)
    return None, None, None, pax, False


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


def _aplicar_opcional_asignacion(
    asig,
    grupo,
    tipo_servicio: str,
    es_opcional: bool,
    pax_opcional: Optional[int],
    pax_opc_est: Optional[int],
    pax_opc_pdr: Optional[int],
    pax_opc_gui: Optional[int],
    db: Session,
    copiar_de_grupo_si_vacio: bool = False,
):
    """Aplica estado opcional y desglose (PAX, acompañantes, guías/staff) a una asignación y sincroniza con Grupo."""
    tipo_u = (tipo_servicio or "").upper()
    asig.es_opcional = bool(es_opcional)

    if not es_opcional:
        asig.pax_asignados = None
        asig.estudiantes_asignados = None
        asig.padres_asignados = None
        asig.guias_asignados = None
        if grupo:
            campo = TIPO_A_CAMPO_PAX.get(tipo_u)
            if campo and hasattr(grupo, campo) and (pax_opcional is not None or tipo_u == "DISCO"):
                setattr(grupo, campo, None)
            if tipo_u == "DISCO":
                otras_opc = db.query(models.Asignacion).join(models.FechaEvento).join(models.Evento).filter(
                    models.Asignacion.grupo_id == grupo.id,
                    models.Asignacion.id != asig.id,
                    models.Asignacion.es_opcional == True,
                    models.Evento.tipo == "DISCO",
                ).first()
                if not otras_opc:
                    grupo.disco_opcional_estudiantes = None
                    grupo.disco_opcional_padres = None
                    grupo.disco_opcional_guias = None
        return

    tiene_desglose = (
        pax_opc_est is not None
        or pax_opc_pdr is not None
        or pax_opc_gui is not None
    )

    if tiene_desglose:
        est_val = max(0, int(pax_opc_est or 0))
        pdr_val = max(0, int(pax_opc_pdr or 0))
        gui_val = max(0, int(pax_opc_gui or 0))
        total_opc = est_val + pdr_val + gui_val

        if total_opc > 0:
            asig.estudiantes_asignados = est_val
            asig.padres_asignados = pdr_val
            asig.guias_asignados = gui_val
            asig.pax_asignados = total_opc
            if grupo and tipo_u == "DISCO":
                grupo.disco_opcional_estudiantes = est_val
                grupo.disco_opcional_padres = pdr_val
                grupo.disco_opcional_guias = gui_val
                # Limpiar override plano para que finanzas aplique liberación sobre el desglose
                grupo.pagantes_finales_disco_opcional = None
        else:
            asig.estudiantes_asignados = None
            asig.padres_asignados = None
            asig.guias_asignados = None
            asig.pax_asignados = None
            if grupo and tipo_u == "DISCO":
                grupo.disco_opcional_estudiantes = None
                grupo.disco_opcional_padres = None
                grupo.disco_opcional_guias = None
                grupo.pagantes_finales_disco_opcional = None
        return

    if pax_opcional is not None:
        asig.estudiantes_asignados = None
        asig.padres_asignados = None
        asig.guias_asignados = None
        asig.pax_asignados = pax_opcional if pax_opcional > 0 else None
        if grupo:
            campo = TIPO_A_CAMPO_PAX.get(tipo_u)
            if campo and hasattr(grupo, campo):
                setattr(grupo, campo, None if pax_opcional == 0 else pax_opcional)
        return

    if copiar_de_grupo_si_vacio and tipo_u == "DISCO" and grupo is not None:
        g_est = getattr(grupo, "disco_opcional_estudiantes", None)
        g_pdr = getattr(grupo, "disco_opcional_padres", None)
        g_gui = getattr(grupo, "disco_opcional_guias", None)
        if g_est is not None or g_pdr is not None or g_gui is not None:
            est_val = max(0, int(g_est or 0))
            pdr_val = max(0, int(g_pdr or 0))
            gui_val = max(0, int(g_gui or 0))
            total_opc = est_val + pdr_val + gui_val
            if total_opc > 0:
                asig.estudiantes_asignados = est_val
                asig.padres_asignados = pdr_val
                asig.guias_asignados = gui_val
                asig.pax_asignados = total_opc



class EditarFechaEventoBody(BaseModel):
    evento_id: int
    fecha_nueva: date
    con_alcohol: bool
    es_mix_evento: bool = False  # Mix (pulsera)
    tematica_id: Optional[int] = None
    es_privado: bool = False
    empresa_privada_id: Optional[int] = None
    horario: Optional[str] = None
    show: Optional[str] = None
    animador: Optional[str] = None
    cantidad_cajas: Optional[int] = None
    cantidad_seguridad: Optional[int] = None
    cantidad_limpieza: Optional[int] = None
    cantidad_ambulancias: Optional[int] = None


# =========================================================
# GET CALENDARIO
# =========================================================
@router.get("/")
def calendario(
    db: Session = Depends(get_db),
    fecha_desde: Optional[date] = None,
    fecha_hasta: Optional[date] = None,
):

    resources = []
    events = []

    # Si no se especifica fecha_desde, cargar sólo desde el inicio del mes actual (optimización)
    # fecha_hasta: sin límite superior por defecto (carga todo el futuro)
    # Esto permite carga lazy: el frontend pide el pasado bajo demanda.

    # Fila superior para servicios/eventos globales
    resources.append({
        "id": "servicios-parent",
        "title": "SERVICIOS",
        "order": 0,
        "extendedProps": {
            "esEmpresa": True,
            "empresaNombre": "SERVICIOS",
        }
    })

    tipos_servicios = [
        ("BIENVENIDA", "Bienvenida"),
        ("ZACARIAS", "Zacarias"),
        ("POOL", "Cascata / Pool"),
        ("MULTIPARQUE", "Multiparque"),
        ("PARADOR", "Parador"),
        ("CABRAL", "Cabral"),
        ("HIELO", "Bar de Hielo"),
        ("CENA", "Velas"),
        ("DISCO", "Boliches"),
        ("SURF", "Surf"),
        ("UNIPRAIAS", "Unipraias"),
        ("BETO", "Beto Carrero"),
        ("BARCO", "Barco Pirata"),
        ("CRISTO", "Cristo Luz"),
        # CAMPAMENTO: deprecated, oculto del calendario pero preservado en BD
        # SUNSET: deprecated, oculto del calendario pero preservado en BD
    ]

    for i, (tipo_id, tipo_nombre) in enumerate(tipos_servicios):
        resources.append({
            "id": f"servicio-{tipo_id}",
            "parentId": "servicios-parent",
            "title": tipo_nombre,
            "order": 0.1 + (i * 0.01),
            "extendedProps": {
                "esServicio": True,
                "servicioTipo": tipo_id
            }
        })

    # Mapeo seguro grupo_id -> hoteles en un solo query sin lazy-loading
    hoteles_por_grupo = defaultdict(list)
    pendientes_por_grupo = {}
    try:
        rows = (
            db.query(
                models.AnotacionGrupo.grupo_id,
                models.HotelGrupoSegmento.hotel_nombre,
                models.HotelGrupoSegmento.cant_pax,
            )
            .join(
                models.HotelGrupoSegmento,
                models.HotelGrupoSegmento.anotacion_id == models.AnotacionGrupo.id,
            )
            .all()
        )
        for gid, hnom, hpax in rows:
            if gid and hnom:
                hoteles_por_grupo[gid].append({
                    "nombre": hnom,
                    "pax": hpax,
                })
    except Exception as err:
        print(f"Aviso al cargar hoteles para calendario: {err}")

    empresas = db.query(models.Empresa).join(models.Grupo).distinct().all()

    order_counter = 1
    for e in empresas:
        grupos_candidatos = e.grupos
        if fecha_desde:
            grupos_candidatos = [
                g for g in grupos_candidatos
                if (g.fecha_salida and g.fecha_salida >= fecha_desde)
                or (g.fecha_entrada and g.fecha_entrada >= fecha_desde)
                or (not g.fecha_entrada and not g.fecha_salida)
            ]
        if fecha_hasta:
            grupos_candidatos = [
                g for g in grupos_candidatos
                if (g.fecha_entrada and g.fecha_entrada <= fecha_hasta)
                or (g.fecha_salida and g.fecha_salida <= fecha_hasta)
                or (not g.fecha_entrada and not g.fecha_salida)
            ]

        # Si no hay grupos activos para esta empresa en el rango, no agregar filas vacías
        if not grupos_candidatos:
            continue

        empresa_resource_id = f"empresa-{e.id}"
        resources.append({
            "id": empresa_resource_id,
            "title": e.nombre,
            "order": order_counter,
            "extendedProps": {
                "empresaNombre": e.nombre,
                "empresaId": e.id,
                "esEmpresa": True
            }
        })
        order_counter += 1

        for g in grupos_candidatos:
            asigs_por_tipo = defaultdict(int)
            for a in g.asignaciones:
                if a.fecha_evento and a.fecha_evento.evento and asignacion_valida_en_fecha(a, a.fecha_evento.fecha, a.fecha_evento.evento):
                    asigs_por_tipo[a.fecha_evento.evento.tipo] += 1

            pendientes = []
            total_discos = (g.discos_compradas or 0) + (getattr(g, "discos_opcionales", 0) or 0)
            asignadas_disco = asigs_por_tipo["DISCO"]
            if total_discos > 0 and asignadas_disco < total_discos:
                pendientes.append(f"{total_discos - asignadas_disco} disco(s)")

            servicios_check = [
                ("ZACARIAS", "Zacarías", getattr(g, "zacarias_acceso", False) or getattr(g, "zacarias_ultimo_dia", False)),
                ("POOL", "Pool", getattr(g, "pool_acceso", False)),
                ("HIELO", "Bar de Hielo", getattr(g, "bar_hielo", False)),
                ("CENA", "Cena de Velas", getattr(g, "cena_velas", False)),
                ("SURF", "Surf", getattr(g, "surf_acceso", False)),
                ("UNIPRAIAS", "Unipraias", getattr(g, "unipraias_acceso", False)),
                ("BETO", "Beto Carrero", getattr(g, "beto_acceso", False)),
                ("BARCO", "Barco", getattr(g, "barco_acceso", False)),
                ("CRISTO", "Cristo Luz", getattr(g, "cristo_acceso", False)),
                ("MULTIPARQUE", "Multiparque", getattr(g, "multiparque_acceso", False)),
                ("PARADOR", "Parador", getattr(g, "parador_acceso", False)),
            ]

            for tipo_ev, nombre_ev, contratado in servicios_check:
                if contratado and asigs_por_tipo[tipo_ev] == 0:
                    pendientes.append(nombre_ev)

            pendientes_por_grupo[g.id] = list(pendientes)

            resources.append({
                "id": g.id,
                "parentId": empresa_resource_id,
                "title": g.nombre,
                "order": order_counter,
                "extendedProps": {
                    "empresaNombre": e.nombre,
                    "empresaId": e.id,
                    "grupoNombre": g.nombre,
                    "pax": g.cantidad_pax,
                    "estudiantes": g.cantidad_estudiantes or 0,
                    "padres": g.cantidad_padres or 0,
                    "guias": g.cantidad_guias or 0,
                    "fechaEntrada": g.fecha_entrada,
                    "fechaSalida": g.fecha_salida,
                    "permite_alcohol": g.permite_alcohol,
                    "discos_compradas": g.discos_compradas or 0,
                    "discos_opcionales": getattr(g, "discos_opcionales", 0) or 0,
                    "disco_opcional_estudiantes": getattr(g, "disco_opcional_estudiantes", None),
                    "disco_opcional_padres": getattr(g, "disco_opcional_padres", None),
                    "disco_opcional_guias": getattr(g, "disco_opcional_guias", None),
                    "hoteles": hoteles_por_grupo.get(g.id, []),
                    "zacarias_ultimo_dia": getattr(g, "zacarias_ultimo_dia", False),
                    "quinta_comida_acceso": getattr(g, "quinta_comida_acceso", False),
                    "actividades_pendientes": pendientes,
                }
            })
            order_counter += 1

    # =====================================================
    # EVENTOS GLOBALES
    # =====================================================
    fechas_query = db.query(models.FechaEvento)
    if fecha_desde:
        fechas_query = fechas_query.filter(models.FechaEvento.fecha >= fecha_desde)
    if fecha_hasta:
        fechas_query = fechas_query.filter(models.FechaEvento.fecha <= fecha_hasta)
    fechas = fechas_query.all()

    for f in fechas:

        color_map = {
            "DISCO": "yellow",
            "PARQUE": "green",
            "CAMPAMENTO": "#16a34a",
            "ZACARIAS": "#15803d",
            "BIENVENIDA": "#a855f7",
            "POOL": "skyblue",
            "CABRAL": "#0284c7",
            "CENA": "#e2e8f0",
            "HIELO": "#e0f2fe",
            "SURF": "#3b82f6",
            "UNIPRAIAS": "#10b981",
            "BETO": "#ec4899",
            "BARCO": "#8b5cf6",
            "SUNSET": "#f59e0b",
            "CRISTO": "#fcd34d",
            "MULTIPARQUE": "#22c55e",
            "PARADOR": "#f97316",
        }

        # Mix (pulsera) → naranja; con alcohol → rojo; sin alcohol → amarillo (default)
        es_mix = getattr(f, 'es_mix_evento', False)
        if es_mix:
            color = "#f97316"  # Naranja Mix
        elif f.con_alcohol:
            color = "red"
        else:
            color = color_map.get(f.evento.tipo, "gray")

        # Bienvenida como temática de disco → color violeta
        if f.tematica and f.tematica.nombre.strip().lower() == "bienvenida":
            color = "#a855f7"

        if f.es_privado:
            color = "#ede9fe"
            text_color = "#4c1d95"
        else:
            # Text Color: Black si fondo claro
            text_color = "black" if color in ("yellow", "#e2e8f0", "#e0f2fe", "#f59e0b", "#fcd34d") else "white"
        
        capacidad = f.evento.capacidad_maxima
        ocupacion = 0
        turnos = 0

        # Solo computar asignaciones válidas (dentro de la estadía del grupo, ignorando fantasmas fuera de fecha)
        asignaciones_validas = [a for a in f.asignaciones if asignacion_valida_en_fecha(a, f.fecha, f.evento)]

        if f.evento.tipo == "HIELO":
            turnos = len(asignaciones_validas)
            for a in asignaciones_validas:
                if a.pax_asignados is not None:
                    ocupacion += a.pax_asignados
                elif a.grupo:
                    ocupacion += a.grupo.cantidad_pax
        else:
            # Calcular ocupación base (Sumar PAX de las asignaciones explícitas válidas)
            ocupacion = sum(
                (a.pax_asignados if getattr(a, "pax_asignados", None) is not None else a.grupo.cantidad_pax)
                for a in asignaciones_validas if a.grupo
            )

        # Desglose Comida
        con_comida = 0
        sin_comida = 0
        
        if f.evento.tipo == "PARQUE":
            con_comida = sum(a.grupo.cantidad_pax for a in asignaciones_validas if a.grupo and a.grupo.parque_con_comida)
            sin_comida = sum(a.grupo.cantidad_pax for a in asignaciones_validas if a.grupo and not a.grupo.parque_con_comida)
        elif f.evento.tipo == "CAMPAMENTO":
            con_comida = sum(a.grupo.cantidad_pax for a in asignaciones_validas if a.grupo and getattr(a.grupo, "campamento_con_comida", False))
            sin_comida = sum(a.grupo.cantidad_pax for a in asignaciones_validas if a.grupo and not getattr(a.grupo, "campamento_con_comida", False))
        elif f.evento.tipo == "ZACARIAS":
            con_comida = sum(a.grupo.cantidad_pax for a in asignaciones_validas if a.grupo and getattr(a.grupo, "zacarias_con_comida", False))
            sin_comida = sum(a.grupo.cantidad_pax for a in asignaciones_validas if a.grupo and not getattr(a.grupo, "zacarias_con_comida", False))
        elif f.evento.tipo == "POOL":
            con_comida = sum(a.grupo.cantidad_pax for a in asignaciones_validas if a.grupo and a.grupo.pool_con_comida)
            sin_comida = sum(a.grupo.cantidad_pax for a in asignaciones_validas if a.grupo and not a.grupo.pool_con_comida)

        # Título con temática si existe
        if f.evento.tipo == "HIELO":
            capacidad_turno = capacidad or 90
            titulo = f"{f.evento.nombre} (Turnos: {turnos} x {capacidad_turno})"
        elif f.evento.tipo == "BIENVENIDA":
            if capacidad:
                titulo = f"🎉 {f.evento.nombre} ({ocupacion}/{capacidad})"
            else:
                titulo = f"🎉 {f.evento.nombre} ({ocupacion} PAX)"
        else:
            titulo = f"{f.evento.nombre} ({ocupacion}/{capacidad})"
        
        # Para ZACARIAS, contar grupos con campamento y agregar al título
        if f.evento.tipo == "ZACARIAS":
            grupos_con_campamento = sum(
                1 for a in asignaciones_validas if a.grupo and getattr(a.grupo, 'campamento_acceso', False)
            )
            if grupos_con_campamento > 0:
                titulo += f"\n🏕️ {grupos_con_campamento} con campamento"

        horario_val = getattr(f, "horario", None)
        if horario_val:
            titulo += f" - ⏰ {horario_val}"

        if f.tematica:
            titulo += f"\n{f.tematica.nombre}"
        
        # Anotaciones internas exclusivas para admin y equipo (Show, Animador, Cajas y Seguridad en boliches)
        show_val = (getattr(f, "show", None) or "").strip()
        animador_val = (getattr(f, "animador", None) or "").strip()
        cajas_val = getattr(f, "cantidad_cajas", None)
        seguridad_val = getattr(f, "cantidad_seguridad", None)
        limpieza_val = getattr(f, "cantidad_limpieza", None)
        ambulancias_val = getattr(f, "cantidad_ambulancias", None)
        detalles_internos = []
        if show_val:
            detalles_internos.append(f"🎤 {show_val}")
        if animador_val:
            detalles_internos.append(f"🎧 {animador_val}")
        if cajas_val is not None:
            detalles_internos.append(f"💵 {cajas_val} Cajas")
        if seguridad_val is not None:
            detalles_internos.append(f"🛡️ {seguridad_val} Seg.")
        if limpieza_val is not None:
            detalles_internos.append(f"🧹 {limpieza_val} Limp.")
        if ambulancias_val is not None:
            detalles_internos.append(f"🚑 {ambulancias_val} Amb.")
        if detalles_internos:
            titulo += f"\n{' | '.join(detalles_internos)}"

        titulo_extra = ""
        if f.es_privado and f.empresa_privada:
            titulo_extra = f"\nPrivado: {f.empresa_privada.nombre}"

        tooltip_global = f"{f.evento.nombre} ({f.evento.tipo})"
        if horario_val:
            tooltip_global += f"\n⏰ Horario: {horario_val}"
        if getattr(f.evento, "complejo", None):
            tooltip_global += f"\n📍 Lugar/Complejo: {f.evento.complejo}"
        if getattr(f.evento, "ubicacion", None):
            tooltip_global += f"\n🗺️ Ubicación: {f.evento.ubicacion}"
        tooltip_global += f"\n👥 Ocupación: {ocupacion} PAX"
        if capacidad:
            tooltip_global += f" / {capacidad}"
        if show_val:
            tooltip_global += f"\n🎤 Show: {show_val}"
        if animador_val:
            tooltip_global += f"\n🎧 Animador / DJ: {animador_val}"
        if cajas_val is not None:
            tooltip_global += f"\n💵 Cajas: {cajas_val}"
        if seguridad_val is not None:
            tooltip_global += f"\n🛡️ Seguridad: {seguridad_val}"
        if limpieza_val is not None:
            tooltip_global += f"\n🧹 Limpieza: {limpieza_val}"
        if ambulancias_val is not None:
            tooltip_global += f"\n🚑 Ambulancias: {ambulancias_val}"

        events.append({
            "id": f"id-{f.id}",
            "resourceId": f"servicio-{f.evento.tipo.upper()}",
            "start": f.fecha,
            "end": f.fecha + timedelta(days=1),
            "title": titulo + titulo_extra, 
            "backgroundColor": color,
            "textColor": text_color,
            "extendedProps": {
                "tooltip": tooltip_global,
                "evento_id": f.evento_id,
                "evento_tipo": f.evento.tipo.upper(),
                "evento_nombre": f.evento.nombre,
                "nombre_evento": f.evento.nombre,
                "tipo": "servicio_global",
                "con_alcohol": f.con_alcohol,
                "es_mix_evento": getattr(f, 'es_mix_evento', False),
                "horario": getattr(f, "horario", None),
                "ocupacion": ocupacion,
                "capacidad": capacidad,
                "con_comida": con_comida,
                "sin_comida": sin_comida,
                "turnos": turnos,
                "pax_total": ocupacion,
                "tematica_id": f.tematica_id,
                "tematica_nombre": f.tematica.nombre if f.tematica else None,
                "es_privado": f.es_privado,
                "empresa_privada_id": f.empresa_privada_id,
                "empresa_privada_nombre": f.empresa_privada.nombre if f.empresa_privada else None,
                "empresa_privada": f.empresa_privada.nombre if f.empresa_privada else None,
                "show": getattr(f, "show", None),
                "animador": getattr(f, "animador", None),
                "cantidad_cajas": getattr(f, "cantidad_cajas", None),
                "cantidad_seguridad": getattr(f, "cantidad_seguridad", None),
                "cantidad_limpieza": getattr(f, "cantidad_limpieza", None),
                "cantidad_ambulancias": getattr(f, "cantidad_ambulancias", None)
            }
        })

    # =====================================================
    # RESUMEN GRUPOS POR DIA (CON / SIN / MIX ALCOHOL)
    # =====================================================
    resumen_discos = defaultdict(lambda: {
        "con": {"total": 0},
        "sin": {"total": 0},
        "mix": {"total": 0}
    })

    for empresa in empresas:
        for grupo in empresa.grupos:
            es_mix_g = getattr(grupo, 'es_mix_grupo', False)
            if es_mix_g:
                bucket = "mix"
            elif grupo.permite_alcohol:
                bucket = "con"
            else:
                bucket = "sin"
            estudiantes = grupo.cantidad_estudiantes or 0
            padres = grupo.cantidad_padres or 0
            guias = grupo.cantidad_guias or 0
            total = estudiantes + padres + guias

            current_date = grupo.fecha_entrada
            while current_date < grupo.fecha_salida:
                # Aplicar filtro de rango si está presente
                if fecha_desde and current_date < fecha_desde:
                    current_date = current_date + timedelta(days=1)
                    continue
                if fecha_hasta and current_date > fecha_hasta:
                    break
                resumen_discos[current_date][bucket]["total"] += total
                current_date = current_date + timedelta(days=1)

    for fecha, totales in resumen_discos.items():
        if not (totales["con"]["total"] or totales["sin"]["total"] or totales["mix"]["total"]):
            continue

        con = totales["con"]
        sin = totales["sin"]
        mix = totales["mix"]

        titulo = (
            "Resumen grupos\n"
            f"TOTAL C/A: {con['total']}\n"
            f"TOTAL S/A: {sin['total']}\n"
            f"TOTAL MIX: {mix['total']}"
        )

        events.append({
            "id": f"resumen-disco-{fecha}",
            "resourceId": "servicio-DISCO",
            "start": fecha,
            "end": fecha + timedelta(days=1),
            "title": titulo,
            "backgroundColor": "#f8fafc",
            "textColor": "#0f172a",
            "borderColor": "#e2e8f0",
            "extendedProps": {
                "tipo": "resumen_servicios",
                "resumen_tipo": "grupos"
            }
        })

    # =====================================================
    # GRUPOS (LOGICA SPLIT)
    # =====================================================

    # Pre-cargar horarios personalizados de Zacarías por empresa
    horarios_zacarias = {}
    try:
        hz_rows = (
            db.query(models.HorarioEmpresa)
            .join(models.FechaEvento, models.HorarioEmpresa.fecha_evento_id == models.FechaEvento.id)
            .join(models.Evento, models.FechaEvento.evento_id == models.Evento.id)
            .filter(models.Evento.tipo == "ZACARIAS")
            .all()
        )
        for hz in hz_rows:
            horarios_zacarias[(hz.empresa_id, hz.fecha_evento_id)] = hz
    except Exception as err:
        print(f"Aviso al cargar horarios Zacarias: {err}")

    for e in empresas:
        grupos_candidatos = e.grupos
        if fecha_desde:
            grupos_candidatos = [
                g for g in grupos_candidatos
                if (g.fecha_salida and g.fecha_salida >= fecha_desde)
                or (g.fecha_entrada and g.fecha_entrada >= fecha_desde)
                or (not g.fecha_entrada and not g.fecha_salida)
            ]
        if fecha_hasta:
            grupos_candidatos = [
                g for g in grupos_candidatos
                if (g.fecha_entrada and g.fecha_entrada <= fecha_hasta)
                or (g.fecha_salida and g.fecha_salida <= fecha_hasta)
                or (not g.fecha_entrada and not g.fecha_salida)
            ]
        for g in grupos_candidatos:
            pendientes = pendientes_por_grupo.get(g.id, [])

            # info extra para tooltip
            alcohol_txt = "MIX (pulsera)" if getattr(g, 'es_mix_grupo', False) else ("SI" if g.permite_alcohol else "NO")
            
            # Campamento Logic
            if getattr(g, 'campamento_acceso', False):
                campamento_txt = "SI (Con Comida)" if getattr(g, 'campamento_con_comida', False) else "SI (Sin Comida)"
            else:
                campamento_txt = "NO"

            # Zacarias Logic
            if getattr(g, 'zacarias_acceso', False):
                zacarias_txt = "SI (Con Comida)" if getattr(g, 'zacarias_con_comida', False) else "SI (Sin Comida)"
            else:
                zacarias_txt = "NO"

            # Pool Logic
            if g.pool_acceso:
                pool_txt = "SI (Con Comida)" if g.pool_con_comida else "SI (Sin Comida)"
            else:
                pool_txt = "NO"

            tooltip = (
                f"Empresa: {e.nombre}\n"
                f"Grupo: {g.nombre}\n"
                f"PAX: {g.cantidad_pax}\n"
                f"Entrada: {g.fecha_entrada}\n"
                f"Salida: {g.fecha_salida}\n"
                f"Discos Compradas: {g.discos_compradas}\n"
                f"----------------\n"
                f"Alcohol: {alcohol_txt}\n"
                f"Campamento: {campamento_txt}\n"
                f"Zacarias: {zacarias_txt}\n"
                f"Zacarías Último Día: {'SI' if getattr(g, 'zacarias_ultimo_dia', False) else 'NO'}\n"
                f"Quinta Comida: {'SI' if getattr(g, 'quinta_comida_acceso', False) else 'NO'}\n"
                f"Pool: {pool_txt}\n"
                f"Cena de Velas: {'SI' if getattr(g, 'cena_velas', False) else 'NO'}\n"
                f"Bar de hielo: {'SI' if g.bar_hielo else 'NO'}\n"
                f"Surf: {'SI' if getattr(g, 'surf_acceso', False) else 'NO'}\n"
                f"Unipraias: {'SI' if getattr(g, 'unipraias_acceso', False) else 'NO'}\n"
                f"Beto Carrero: {'SI' if getattr(g, 'beto_acceso', False) else 'NO'}\n"
                f"Barco Pirata: {'SI' if getattr(g, 'barco_acceso', False) else 'NO'}\n"
                f"Cristo Luz: {'SI' if getattr(g, 'cristo_acceso', False) else 'NO'}\n"
                f"Multiparque: {'SI' if getattr(g, 'multiparque_acceso', False) else 'NO'}\n"
                f"Parador: {'SI' if getattr(g, 'parador_acceso', False) else 'NO'}"
            )
            if pendientes:
                tooltip += f"\n----------------\n⚠️ Faltan asignar: {', '.join(pendientes)}"

            # Color del grupo según tipo de alcohol
            es_mix_g = getattr(g, 'es_mix_grupo', False)
            if es_mix_g:
                bg_color_grupo = "#f97316"  # Naranja Mix
                text_color_grupo = "white"
            elif g.permite_alcohol:
                bg_color_grupo = "#ef4444"  # Rojo Con Alcohol
                text_color_grupo = "white"
            else:
                bg_color_grupo = "#FFFF00"  # Amarillo Sin Alcohol
                text_color_grupo = "black"

            # Mapa de asignaciones por fecha (lista para soportar multiples)
            mapa_asignaciones = defaultdict(list)
            for a in g.asignaciones:
                if a.fecha_evento and asignacion_valida_en_fecha(a, a.fecha_evento.fecha, a.fecha_evento.evento):
                    mapa_asignaciones[a.fecha_evento.fecha].append(a)

            # Iterar dia por dia
            current_date = g.fecha_entrada
            fecha_fin = (g.fecha_salida + timedelta(days=1)) if getattr(g, 'zacarias_ultimo_dia', False) else g.fecha_salida
            # Aplicar filtro de rango de fechas para limitar los eventos generados
            if fecha_desde and current_date < fecha_desde:
                current_date = fecha_desde
            if fecha_hasta and fecha_fin > fecha_hasta + timedelta(days=1):
                fecha_fin = fecha_hasta + timedelta(days=1)
            while current_date < fecha_fin:
                next_date = current_date + timedelta(days=1)
                
                # Check si hay asignaciones (lista)
                asignaciones_dia = mapa_asignaciones.get(current_date, [])

                if asignaciones_dia:
                    # RENDERIZAR ASIGNACIONES (Iterar sobre la lista)
                    asignaciones_hielo = [a for a in asignaciones_dia if a.fecha_evento.evento.tipo == "HIELO"]
                    otras_asignaciones = [a for a in asignaciones_dia if a.fecha_evento.evento.tipo != "HIELO"]

                    for asignacion in otras_asignaciones:
                        color_map = {
                            "DISCO": "#000000",    # Negro
                            "PARQUE": "#16a34a",   # Verde
                            "CAMPAMENTO": "#16a34a",
                            "ZACARIAS": "#15803d",
                            "BIENVENIDA": "#a855f7",
                            "POOL": "#0ea5e9",     # Azul claro
                            "CABRAL": "#0369a1",   # Azul océano
                            "CENA": "#94a3b8",     # Gris
                            "HIELO": "#e0f2fe",    # Celeste claro
                            "SURF": "#3b82f6",     # Azul
                            "UNIPRAIAS": "#10b981",# Verde esmeralda
                            "BETO": "#ec4899",     # Rosa
                            "BARCO": "#8b5cf6",    # Morado
                            "SUNSET": "#f59e0b",   # Naranja dorado (deprecated)
                            "CRISTO": "#fcd34d",   # Amarillo/Dorado claro
                            "MULTIPARQUE": "#22c55e", # Verde brillante
                            "PARADOR": "#f97316",  # Naranja
                        }
                        bg_color_asig = color_map.get(asignacion.fecha_evento.evento.tipo, "gray")
                        text_color_asig = "black" if bg_color_asig in ["#e0f2fe", "#f59e0b", "#fcd34d"] else "white"

                        es_opc = bool(getattr(asignacion, "es_opcional", False))
                        titulo_asig = asignacion.fecha_evento.evento.nombre
                        horario_asig = getattr(asignacion.fecha_evento, "horario", None)
                        tipo_asig = asignacion.fecha_evento.evento.tipo.upper()

                        # Leer PAX opcional guardado en el grupo (pagantes_finales_<servicio>)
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
                        campo_pax = TIPO_A_CAMPO_PAX.get(tipo_asig)
                        opc_est, opc_pdr, opc_gui, pax_opcional_guardado, tiene_desglose_opc = _extraer_desglose_opcional(
                            asignacion, g, tipo_asig, campo_pax
                        )

                        if tipo_asig == "BIENVENIDA":
                            titulo_asig = f"🎉 {titulo_asig}"
                            if horario_asig:
                                titulo_asig += f" ({horario_asig})"
                        # Agregar horario personalizado de empresa para Zacarías
                        if tipo_asig == "ZACARIAS":
                            hz_key = (e.id, asignacion.fecha_evento_id)
                            hz = horarios_zacarias.get(hz_key)
                            if hz:
                                titulo_asig += f" ⏰ {hz.horario}"
                                if hz.nota:
                                    titulo_asig += f" ({hz.nota})"
                        # Indicador campamento para grupos con campamento_acceso asignados a Zacarías
                        if tipo_asig == "ZACARIAS" and getattr(g, 'campamento_acceso', False):
                            titulo_asig += "\n🏕️ Camp."
                        if es_opc:
                            if tiene_desglose_opc and tipo_asig == "DISCO":
                                titulo_asig += f"\nOpcional: {pax_opcional_guardado} ({opc_est}P/{opc_pdr}A/{opc_gui}G)"
                            elif pax_opcional_guardado is not None:
                                titulo_asig += f"\nOpcional: {pax_opcional_guardado} PAX"
                            else:
                                titulo_asig += "\nOpcional vendida"

                        tooltip_asig = f"Asignado: {asignacion.fecha_evento.evento.nombre}"
                        if tipo_asig == "BIENVENIDA":
                            tooltip_asig = f"🎉 Bienvenida: {asignacion.fecha_evento.evento.nombre}"
                            if horario_asig:
                                tooltip_asig += f" - Horario: {horario_asig}"
                        elif horario_asig:
                            tooltip_asig += f" ({horario_asig})"
                        if es_opc:
                            if tiene_desglose_opc and tipo_asig == "DISCO":
                                tooltip_asig += f" (Opcional: {opc_est} PAX, {opc_pdr} Acomp., {opc_gui} Guías/Staff — Total {pax_opcional_guardado})"
                            elif pax_opcional_guardado is not None:
                                tooltip_asig += f" (Opcional: {pax_opcional_guardado} PAX)"
                            else:
                                tooltip_asig += " (Opcional vendida)"

                        events.append({
                            "resourceId": g.id, # ID del Grupo ahora es la fila
                            "start": current_date,
                            "end": next_date,
                            "title": titulo_asig,
                            "backgroundColor": bg_color_asig,
                            "borderColor": "transparent",
                            "textColor": text_color_asig,
                            "extendedProps": {
                                "tipo": "asignacion",
                                "grupo_id": g.id,
                                "fecha": current_date,
                                "asignacion_id": asignacion.id,
                                "nombre_evento": asignacion.fecha_evento.evento.nombre,
                                "evento_id_num": asignacion.fecha_evento.evento.id,
                                "evento_tipo": tipo_asig,
                                "horario": horario_asig,
                                "empresa_nombre": e.nombre,
                                "es_opcional": es_opc,
                                "pax_opcional": pax_opcional_guardado,
                                "pax_opcional_estudiantes": opc_est,
                                "pax_opcional_padres": opc_pdr,
                                "pax_opcional_guias": opc_gui,
                                "grupo_estudiantes": g.cantidad_estudiantes or 0,
                                "grupo_padres": g.cantidad_padres or 0,
                                "grupo_guias": g.cantidad_guias or 0,
                                "grupo_pax_total": g.cantidad_pax,
                                "tooltip": tooltip_asig
                            }
                        })

                    if asignaciones_hielo:
                        color_map = {
                            "HIELO": "#e0f2fe"
                        }
                        bg_color_asig = color_map.get("HIELO", "gray")
                        text_color_asig = "black"
                        turnos = len(asignaciones_hielo)
                        nombre_base = asignaciones_hielo[0].fecha_evento.evento.nombre

                        # Datos opcionales y PAX
                        pax_opcional_guardado = getattr(g, "pagantes_finales_hielo", None)
                        es_opc = any(bool(getattr(a, "es_opcional", False)) for a in asignaciones_hielo)

                        pax_total_hielo = 0
                        for a_hielo in asignaciones_hielo:
                            pax_asig = getattr(a_hielo, "pax_asignados", None)
                            pax_total_hielo += pax_asig if pax_asig is not None else (g.cantidad_pax or 0)

                        titulo = f"{nombre_base} {turnos} TURNOS" if turnos > 1 else nombre_base
                        if es_opc:
                            if pax_opcional_guardado is not None:
                                titulo += f"\nOpcional: {pax_opcional_guardado} PAX"
                            else:
                                titulo += "\nOpcional vendida"

                        tooltip_hielo = f"Asignado: {nombre_base} ({turnos} TURNOS - {pax_total_hielo} PAX)" if turnos > 1 else f"Asignado: {nombre_base} ({pax_total_hielo} PAX)"
                        if es_opc:
                            if pax_opcional_guardado is not None:
                                tooltip_hielo += f" (Opcional: {pax_opcional_guardado} PAX)"
                            else:
                                tooltip_hielo += " (Opcional vendida)"

                        events.append({
                            "resourceId": g.id,
                            "start": current_date,
                            "end": next_date,
                            "title": titulo,
                            "backgroundColor": bg_color_asig,
                            "borderColor": "transparent",
                            "textColor": text_color_asig,
                            "extendedProps": {
                                "tipo": "asignacion",
                                "grupo_id": g.id,
                                "fecha": current_date,
                                "asignacion_id": asignaciones_hielo[0].id,
                                "nombre_evento": nombre_base,
                                "evento_id_num": asignaciones_hielo[0].fecha_evento.evento.id,
                                "evento_tipo": "HIELO",
                                "empresa_nombre": e.nombre,
                                "es_opcional": es_opc,
                                "pax_opcional": pax_opcional_guardado,
                                "grupo_pax_total": g.cantidad_pax,
                                "turnos": turnos,
                                "tooltip": tooltip_hielo
                            }
                        })

                else:
                    # RENDERIZAR FRAGMENTO DE GRUPO (Solo si no hay NINGUNA asignacion)
                    es_salida_zac = (current_date == g.fecha_salida and getattr(g, 'zacarias_ultimo_dia', False))
                    cell_title = f"{g.nombre} (Zacarías Salida)" if es_salida_zac else g.nombre
                    cell_bg = "#bbf7d0" if es_salida_zac else bg_color_grupo
                    cell_border = "#15803d" if es_salida_zac else bg_color_grupo
                    cell_text = "#14532d" if es_salida_zac else text_color_grupo
                    
                    events.append({
                        "resourceId": g.id, # ID del Grupo
                        "start": current_date,
                        "end": next_date,
                        "title": cell_title,
                        "backgroundColor": cell_bg,
                        "borderColor": cell_border,
                        "textColor": cell_text,
                        "extendedProps": {
                            "tipo": "grupo",
                            "grupo_id": g.id,
                            "empresa_nombre": e.nombre,
                            "tooltip": tooltip + ("\n🌲 Zacarías día de salida habilitado" if es_salida_zac else ""),
                            "tiene_quinta_comida": bool(getattr(g, 'quinta_comida_acceso', False)),
                            "zacarias_ultimo_dia": bool(getattr(g, 'zacarias_ultimo_dia', False)),
                            "es_ultimo_dia_zacarias": es_salida_zac,
                            "actividades_pendientes": pendientes,
                        }
                    })

                current_date = next_date

    return {"resources": resources, "events": events, "fecha_desde": fecha_desde, "fecha_hasta": fecha_hasta}


# =========================================================
# GET CALENDARIO RESUMEN (Vista comprimida por empresa/tipo)
# =========================================================
@router.get("/resumen")
def calendario_resumen(db: Session = Depends(get_db)):
    """
    Devuelve una vista comprimida del calendario:
    - Una fila por cada combinación única de (empresa, tipo_alcohol, fecha_entrada, fecha_salida)
    - Por cada día, el total de PAX agrupado por servicio asignado
    """
    empresas = (
        db.query(models.Empresa)
        .join(models.Grupo)
        .distinct()
        .order_by(models.Empresa.nombre)
        .all()
    )

    resources = []
    events = []
    servicios_abiertos = defaultdict(dict)

    color_map_servicios = {
        "DISCO": "yellow",
        "PARQUE": "green",
        "CAMPAMENTO": "#16a34a",
        "ZACARIAS": "#15803d",
        "BIENVENIDA": "#a855f7",
        "POOL": "skyblue",
        "CABRAL": "#0284c7",
        "CENA": "#e2e8f0",
        "HIELO": "#e0f2fe",
        "SURF": "#3b82f6",
        "UNIPRAIAS": "#10b981",
        "BETO": "#ec4899",
        "BARCO": "#8b5cf6",
        "SUNSET": "#f59e0b",
        "CRISTO": "#fcd34d",
        "MULTIPARQUE": "#22c55e",
        "PARADOR": "#f97316",
    }

    # Registrar también los servicios abiertos sin asignaciones.
    for fecha_evento in db.query(models.FechaEvento).all():
        tipo_servicio = fecha_evento.evento.tipo.upper()
        color = color_map_servicios.get(tipo_servicio, "gray")
        if getattr(fecha_evento, "es_mix_evento", False):
            color = "#f97316"
        elif fecha_evento.con_alcohol:
            color = "red"
        if fecha_evento.tematica and fecha_evento.tematica.nombre.strip().lower() == "bienvenida":
            color = "#a855f7"
        if fecha_evento.es_privado:
            color = "#ede9fe"

        fecha = str(fecha_evento.fecha)
        servicios_abiertos[fecha][fecha_evento.evento.nombre] = color

    # Agrupamos grupos por (empresa_id, empresa_nombre, tipo_alcohol, fecha_entrada, fecha_salida)
    slot_map: dict = {}

    for empresa in empresas:
        for grupo in empresa.grupos:
            es_mix = getattr(grupo, "es_mix_grupo", False)
            if es_mix:
                tipo = "mix"
            elif grupo.permite_alcohol:
                tipo = "con"
            else:
                tipo = "sin"

            key = (empresa.id, empresa.nombre, tipo, grupo.fecha_entrada, grupo.fecha_salida)
            if key not in slot_map:
                slot_map[key] = []
            slot_map[key].append(grupo)

    color_map_tipo = {
        "mix": {"bg": "#f97316", "text": "white"},
        "con": {"bg": "#ef4444", "text": "white"},
        "sin": {"bg": "#fef08a", "text": "#1e293b"},
    }

    for idx, (key, grupos) in enumerate(slot_map.items()):
        empresa_id, empresa_nombre, tipo, fecha_entrada, fecha_salida = key

        resource_id = f"resumen-{empresa_id}-{tipo}-{fecha_entrada}-{fecha_salida}"
        tipo_label = {"mix": "MIX", "con": "C/A", "sin": "S/A"}[tipo]
        entrada_str = fecha_entrada.strftime("%d/%m") if fecha_entrada else "?"
        salida_str = fecha_salida.strftime("%d/%m") if fecha_salida else "?"

        resources.append({
            "id": resource_id,
            "title": f"{empresa_nombre} — {tipo_label}  ·  {entrada_str}→{salida_str}",
            "extendedProps": {
                "empresaNombre": empresa_nombre,
                "empresaId": empresa_id,
                "tipoAlcohol": tipo,
                "tipoLabel": tipo_label,
                "fechaEntrada": str(fecha_entrada),
                "fechaSalida": str(fecha_salida),
                "totalGrupos": len(grupos),
                "orden": idx,
            },
        })

        # Por cada día del rango, acumulamos PAX por servicio
        current_date = fecha_entrada
        while current_date < fecha_salida:
            next_date = current_date + timedelta(days=1)

            # servicios_pax: {nombre_servicio: pax_total}
            servicios_pax: dict = {}
            servicios_colores: dict = {}

            for grupo in grupos:
                pax = grupo.cantidad_pax
                asigs_hoy = [
                    a for a in grupo.asignaciones
                    if a.fecha_evento and a.fecha_evento.fecha == current_date
                    and asignacion_valida_en_fecha(a, current_date, a.fecha_evento.evento)
                ]
                for a in asigs_hoy:
                    nombre_ev = a.fecha_evento.evento.nombre
                    servicios_pax[nombre_ev] = servicios_pax.get(nombre_ev, 0) + pax
                    servicios_colores[nombre_ev] = servicios_abiertos.get(
                        str(current_date), {}
                    ).get(nombre_ev, color_map_tipo[tipo]["bg"])

            if servicios_pax:
                colors = color_map_tipo[tipo]
                # Título multilinea: "DISCO 876 / PARQUE 200"
                partes = [f"{k} {v}" for k, v in servicios_pax.items()]
                titulo = " / ".join(partes)

                events.append({
                    "resourceId": resource_id,
                    "start": str(current_date),
                    "end": str(next_date),
                    "title": titulo,
                    "backgroundColor": colors["bg"],
                    "borderColor": "transparent",
                    "textColor": colors["text"],
                    "extendedProps": {
                        "serviciosPax": servicios_pax,
                        "serviciosColores": servicios_colores,
                        "totalPax": sum(servicios_pax.values()),
                    },
                })

            current_date = next_date

    return {
        "resources": resources,
        "events": events,
        "serviciosAbiertos": {
            fecha: dict(servicios)
            for fecha, servicios in servicios_abiertos.items()
        },
    }


# =========================================================
# GET CALENDARIO PORTAL (READ ONLY - FILTRADO)
# =========================================================
@router.get("/portal/{codigo_acceso}")
def calendario_portal(codigo_acceso: str, db: Session = Depends(get_db)):

    codigo_normalizado = codigo_acceso.strip().lower()
    empresa = db.query(models.Empresa).filter(
        func.lower(models.Empresa.codigo_acceso) == codigo_normalizado
    ).first()

    link_personalizado = None
    empresas = []

    if empresa:
        empresas = [empresa]
    else:
        link_personalizado = db.query(models.LinkPersonalizado).filter(
            func.lower(models.LinkPersonalizado.token) == codigo_normalizado,
            models.LinkPersonalizado.activo == True
        ).first()
        if link_personalizado:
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

    # Extraer filtros si es un link personalizado
    servicios_permitidos = None
    eventos_permitidos_ids = None
    grupos_permitidos_ids = None

    if link_personalizado:
        if link_personalizado.servicios_permitidos:
            servicios_permitidos = set(s.strip().upper() for s in link_personalizado.servicios_permitidos.split(",") if s.strip())
        if link_personalizado.eventos_permitidos:
            eventos_permitidos_ids = set(int(x.strip()) for x in link_personalizado.eventos_permitidos.split(",") if x.strip().isdigit())
        if link_personalizado.grupos_permitidos:
            grupos_permitidos_ids = set(int(x.strip()) for x in link_personalizado.grupos_permitidos.split(",") if x.strip().isdigit())

    resources = []
    events = []
    servicios_globales = {}

    # Fila superior para servicios/eventos globales
    resources.append({
        "id": "eventos",
        "title": "Servicios",
        "order": 0,
    })

    # Mapeo seguro grupo_id -> hoteles en portal
    hoteles_por_grupo = defaultdict(list)
    try:
        rows = (
            db.query(
                models.AnotacionGrupo.grupo_id,
                models.HotelGrupoSegmento.hotel_nombre,
                models.HotelGrupoSegmento.cant_pax,
            )
            .join(
                models.HotelGrupoSegmento,
                models.HotelGrupoSegmento.anotacion_id == models.AnotacionGrupo.id,
            )
            .all()
        )
        for gid, hnom, hpax in rows:
            if gid and hnom:
                hoteles_por_grupo[gid].append({
                    "nombre": hnom,
                    "pax": hpax,
                })
    except Exception as err:
        print(f"Aviso al cargar hoteles para portal: {err}")

    order_counter = 1
    for emp in empresas:
        empresa_resource_id = f"empresa-{emp.id}"
        resources.append({
            "id": empresa_resource_id,
            "title": emp.nombre,
            "order": order_counter,
            "extendedProps": {
                "empresaNombre": emp.nombre,
                "empresaId": emp.id,
                "esEmpresa": True
            }
        })
        order_counter += 1

        grupos_a_mostrar = emp.grupos
        if grupos_permitidos_ids:
            grupos_a_mostrar = [g for g in grupos_a_mostrar if g.id in grupos_permitidos_ids]

        for g in grupos_a_mostrar:
            resources.append({
                "id": g.id,
                "parentId": empresa_resource_id,
                "title": g.nombre,
                "order": order_counter,
                "extendedProps": {
                    "empresaNombre": emp.nombre,
                    "empresaId": emp.id,
                    "grupoNombre": g.nombre,
                    "pax": g.cantidad_pax,
                    "fechaEntrada": g.fecha_entrada,
                    "fechaSalida": g.fecha_salida,
                    "permite_alcohol": g.permite_alcohol,
                    "es_mix_grupo": getattr(g, 'es_mix_grupo', False),
                    "hoteles": hoteles_por_grupo.get(g.id, []),
                }
            })
            order_counter += 1

    # 2. EVENTS
    fechas_eventos_asignados_ids = set()

    # Pre-cargar horarios personalizados de Zacarías por empresa para el portal
    horarios_zacarias_portal = {}
    try:
        empresa_ids_portal = [emp.id for emp in empresas]
        if empresa_ids_portal:
            hz_rows_portal = (
                db.query(models.HorarioEmpresa)
                .join(models.FechaEvento, models.HorarioEmpresa.fecha_evento_id == models.FechaEvento.id)
                .join(models.Evento, models.FechaEvento.evento_id == models.Evento.id)
                .filter(models.Evento.tipo == "ZACARIAS")
                .filter(models.HorarioEmpresa.empresa_id.in_(empresa_ids_portal))
                .all()
            )
            for hz in hz_rows_portal:
                horarios_zacarias_portal[(hz.empresa_id, hz.fecha_evento_id)] = hz
    except Exception as err:
        print(f"Aviso al cargar horarios Zacarias portal: {err}")

    for emp in empresas:
        grupos_a_mostrar = emp.grupos
        if grupos_permitidos_ids:
            grupos_a_mostrar = [g for g in grupos_a_mostrar if g.id in grupos_permitidos_ids]

        for g in grupos_a_mostrar:
            alcohol_txt = "MIX (pulsera)" if getattr(g, 'es_mix_grupo', False) else ("SI" if g.permite_alcohol else "NO")
            
            if getattr(g, 'campamento_acceso', False):
                campamento_txt = "SI (Con Comida)" if getattr(g, 'campamento_con_comida', False) else "SI (Sin Comida)"
            else:
                campamento_txt = "NO"

            if getattr(g, 'zacarias_acceso', False):
                zacarias_txt = "SI (Con Comida)" if getattr(g, 'zacarias_con_comida', False) else "SI (Sin Comida)"
            else:
                zacarias_txt = "NO"

            if g.pool_acceso:
                pool_txt = "SI (Con Comida)" if g.pool_con_comida else "SI (Sin Comida)"
            else:
                pool_txt = "NO"

            if servicios_permitidos is not None:
                t_lines = [
                    f"Empresa: {emp.nombre}",
                    f"Grupo: {g.nombre}",
                    f"PAX: {g.cantidad_pax}",
                    f"Entrada: {g.fecha_entrada}",
                    f"Salida: {g.fecha_salida}",
                ]
                if "DISCO" in servicios_permitidos:
                    t_lines.append(f"Discos Compradas: {g.discos_compradas}")
                    t_lines.append(f"Alcohol: {alcohol_txt}")
                if "CAMPAMENTO" in servicios_permitidos:
                    t_lines.append(f"Campamento: {campamento_txt}")
                if "ZACARIAS" in servicios_permitidos:
                    t_lines.append(f"Zacarias: {zacarias_txt}")
                if "POOL" in servicios_permitidos:
                    t_lines.append(f"Pool: {pool_txt}")
                if "CENA" in servicios_permitidos:
                    t_lines.append(f"Cena de Velas: {'SI' if getattr(g, 'cena_velas', False) else 'NO'}")
                if "HIELO" in servicios_permitidos:
                    t_lines.append(f"Bar de hielo: {'SI' if g.bar_hielo else 'NO'}")
                if "SURF" in servicios_permitidos:
                    t_lines.append(f"Surf: {'SI' if getattr(g, 'surf_acceso', False) else 'NO'}")
                if "UNIPRAIAS" in servicios_permitidos:
                    t_lines.append(f"Unipraias: {'SI' if getattr(g, 'unipraias_acceso', False) else 'NO'}")
                if "BETO" in servicios_permitidos:
                    t_lines.append(f"Beto Carrero: {'SI' if getattr(g, 'beto_acceso', False) else 'NO'}")
                if "BARCO" in servicios_permitidos:
                    t_lines.append(f"Barco Pirata: {'SI' if getattr(g, 'barco_acceso', False) else 'NO'}")
                if "CRISTO" in servicios_permitidos:
                    t_lines.append(f"Cristo Luz: {'SI' if getattr(g, 'cristo_acceso', False) else 'NO'}")
                if "MULTIPARQUE" in servicios_permitidos:
                    t_lines.append(f"Multiparque: {'SI' if getattr(g, 'multiparque_acceso', False) else 'NO'}")
                if "PARADOR" in servicios_permitidos:
                    t_lines.append(f"Parador: {'SI' if getattr(g, 'parador_acceso', False) else 'NO'}")
                tooltip = "\n".join(t_lines)
            else:
                tooltip = (
                    f"Empresa: {emp.nombre}\n"
                    f"Grupo: {g.nombre}\n"
                    f"PAX: {g.cantidad_pax}\n"
                    f"Entrada: {g.fecha_entrada}\n"
                    f"Salida: {g.fecha_salida}\n"
                    f"Discos Compradas: {g.discos_compradas}\n"
                    f"----------------\n"
                    f"Alcohol: {alcohol_txt}\n"
                    f"Campamento: {campamento_txt}\n"
                    f"Zacarias: {zacarias_txt}\n"
                    f"Pool: {pool_txt}\n"
                    f"Cena de Velas: {'SI' if getattr(g, 'cena_velas', False) else 'NO'}\n"
                    f"Bar de hielo: {'SI' if g.bar_hielo else 'NO'}\n"
                    f"Surf: {'SI' if getattr(g, 'surf_acceso', False) else 'NO'}\n"
                    f"Unipraias: {'SI' if getattr(g, 'unipraias_acceso', False) else 'NO'}\n"
                    f"Beto Carrero: {'SI' if getattr(g, 'beto_acceso', False) else 'NO'}\n"
                    f"Barco Pirata: {'SI' if getattr(g, 'barco_acceso', False) else 'NO'}\n"
                    f"Cristo Luz: {'SI' if getattr(g, 'cristo_acceso', False) else 'NO'}\n"
                    f"Multiparque: {'SI' if getattr(g, 'multiparque_acceso', False) else 'NO'}\n"
                    f"Parador: {'SI' if getattr(g, 'parador_acceso', False) else 'NO'}"
                )

            es_mix_g = getattr(g, 'es_mix_grupo', False)
            if es_mix_g:
                bg_color_grupo = "#f97316"
                text_color_grupo = "white"
            elif g.permite_alcohol:
                bg_color_grupo = "#ef4444"
                text_color_grupo = "white"
            else:
                bg_color_grupo = "#FFFF00"
                text_color_grupo = "black"

            mapa_asignaciones = defaultdict(list)
            for a in g.asignaciones:
                if not a.fecha_evento or not a.fecha_evento.evento:
                    continue

                tipo_ev = (a.fecha_evento.evento.tipo or "").upper()
                if servicios_permitidos is not None and tipo_ev not in servicios_permitidos:
                    continue
                if eventos_permitidos_ids is not None and a.fecha_evento.evento_id not in eventos_permitidos_ids:
                    continue

                mapa_asignaciones[a.fecha_evento.fecha].append(a)
                fechas_eventos_asignados_ids.add(a.fecha_evento.id)

                fecha_evento = a.fecha_evento
                servicio = fecha_evento.evento.nombre
                tematica = fecha_evento.tematica.nombre if fecha_evento.tematica else None
                clave_servicio = (servicio, tematica)
                if clave_servicio not in servicios_globales:
                    servicios_globales[clave_servicio] = {
                        "servicio": servicio,
                        "cantidad": 0,
                        "tematica": tematica,
                    }
                servicios_globales[clave_servicio]["cantidad"] += (
                    a.pax_asignados if a.pax_asignados is not None else g.cantidad_pax
                )

            current_date = g.fecha_entrada
            fecha_fin = (g.fecha_salida + timedelta(days=1)) if getattr(g, 'zacarias_ultimo_dia', False) else g.fecha_salida
            while current_date < fecha_fin:
                next_date = current_date + timedelta(days=1)
                asignaciones_dia = mapa_asignaciones.get(current_date, [])

                if asignaciones_dia:
                    asignaciones_hielo = [a for a in asignaciones_dia if a.fecha_evento.evento.tipo == "HIELO"]
                    otras_asignaciones = [a for a in asignaciones_dia if a.fecha_evento.evento.tipo != "HIELO"]

                    for asignacion in otras_asignaciones:
                        color_map = {"DISCO": "#000000", "PARQUE": "#16a34a", "CAMPAMENTO": "#16a34a", "ZACARIAS": "#15803d", "BIENVENIDA": "#a855f7", "POOL": "#0ea5e9", "CENA": "#94a3b8", "HIELO": "#e0f2fe", "SURF": "#3b82f6", "UNIPRAIAS": "#10b981", "BETO": "#ec4899", "BARCO": "#8b5cf6", "SUNSET": "#f59e0b", "CRISTO": "#fcd34d", "MULTIPARQUE": "#22c55e", "PARADOR": "#f97316"}
                        bg_color_asig = color_map.get(asignacion.fecha_evento.evento.tipo, "gray")
                        text_color_asig = "black" if bg_color_asig in ["#e0f2fe", "#f59e0b", "#fcd34d"] else "white"

                        tematica_nombre = asignacion.fecha_evento.tematica.nombre if asignacion.fecha_evento.tematica else ""
                        es_opc = bool(getattr(asignacion, "es_opcional", False))
                        tipo_asig_portal = (asignacion.fecha_evento.evento.tipo or "").upper()
                        opc_est, opc_pdr, opc_gui, opc_total, tiene_desglose_opc = _extraer_desglose_opcional(
                            asignacion, g, tipo_asig_portal
                        )
                        pax_val = opc_total if (es_opc and opc_total is not None) else (
                            getattr(asignacion, "pax_asignados", None)
                            if getattr(asignacion, "pax_asignados", None) is not None
                            else g.cantidad_pax
                        )

                        titulo_asig = f"{asignacion.fecha_evento.evento.nombre} ({pax_val} PAX)"
                        if tematica_nombre:
                            titulo_asig += f"\n{tematica_nombre}"
                        # Agregar horario personalizado de empresa para Zacarías en el portal
                        if tipo_asig_portal == "ZACARIAS":
                            hz_key_portal = (emp.id, asignacion.fecha_evento_id)
                            hz_portal = horarios_zacarias_portal.get(hz_key_portal)
                            if hz_portal:
                                titulo_asig += f" ⏰ {hz_portal.horario}"
                                if hz_portal.nota:
                                    titulo_asig += f" ({hz_portal.nota})"
                        if es_opc:
                            if tiene_desglose_opc and tipo_asig_portal == "DISCO":
                                titulo_asig += f"\nOpcional: {opc_est}P/{opc_pdr}A/{opc_gui}G"
                            else:
                                titulo_asig += "\nOpcional vendida"

                        events.append({
                            "resourceId": g.id, 
                            "start": current_date,
                            "end": next_date,
                            "title": titulo_asig,
                            "backgroundColor": bg_color_asig,
                            "borderColor": "transparent",
                            "textColor": text_color_asig,
                            "extendedProps": {
                                "tipo": "asignacion",
                                "tooltip": f"{emp.nombre} - Asignado: {asignacion.fecha_evento.evento.nombre}" + (
                                    f" (Opcional: {opc_est} PAX, {opc_pdr} Acomp., {opc_gui} Guías/Staff)"
                                    if (es_opc and tiene_desglose_opc and tipo_asig_portal == "DISCO")
                                    else (" (Opcional vendida)" if es_opc else "")
                                ),
                                "pax": pax_val,
                                "es_opcional": es_opc,
                                "pax_opcional": opc_total if es_opc else None,
                                "pax_opcional_estudiantes": opc_est if es_opc else None,
                                "pax_opcional_padres": opc_pdr if es_opc else None,
                                "pax_opcional_guias": opc_gui if es_opc else None,
                                "nombre_evento": asignacion.fecha_evento.evento.nombre,
                                "evento_id_num": asignacion.fecha_evento.evento.id,
                                "evento_tipo": tipo_asig_portal
                            } 
                        })
                    if asignaciones_hielo:
                        color_map = {"HIELO": "#e0f2fe"}
                        bg_color_asig = color_map.get("HIELO", "gray")
                        text_color_asig = "black"
                        turnos = len(asignaciones_hielo)
                        nombre_base = asignaciones_hielo[0].fecha_evento.evento.nombre
                        
                        pax_total_hielo = 0
                        for a_hielo in asignaciones_hielo:
                            pax_asig = getattr(a_hielo, "pax_asignados", None)
                            pax_total_hielo += pax_asig if pax_asig is not None else g.cantidad_pax

                        titulo = f"{nombre_base} {turnos} TURNOS ({pax_total_hielo} PAX)" if turnos > 1 else f"{nombre_base} ({pax_total_hielo} PAX)"

                        events.append({
                            "resourceId": g.id,
                            "start": current_date,
                            "end": next_date,
                            "title": titulo,
                            "backgroundColor": bg_color_asig,
                            "borderColor": "transparent",
                            "textColor": text_color_asig,
                            "extendedProps": {
                                "tipo": "asignacion",
                                "tooltip": f"{emp.nombre} - {nombre_base}: {turnos} TURNOS",
                                "pax": pax_total_hielo,
                                "nombre_evento": nombre_base,
                                "evento_tipo": "HIELO"
                            }
                        })
                else:
                    events.append({
                        "resourceId": g.id,
                        "start": current_date,
                        "end": next_date,
                        "title": g.nombre,
                        "backgroundColor": bg_color_grupo,
                        "borderColor": bg_color_grupo,
                        "textColor": text_color_grupo,
                        "extendedProps": {"tipo": "grupo", "tooltip": tooltip}
                    })

                current_date = next_date

    # 3. GLOBAL ROW (Solo lo asignado)
    if fecha_eventos_asignados_ids := list(fechas_eventos_asignados_ids):
        fechas_globales = db.query(models.FechaEvento).filter(models.FechaEvento.id.in_(fecha_eventos_asignados_ids)).all()
        
        for f in fechas_globales:
            color_map = {"DISCO": "yellow", "PARQUE": "green", "CAMPAMENTO": "#16a34a", "ZACARIAS": "#15803d", "BIENVENIDA": "#a855f7", "POOL": "skyblue", "CABRAL": "#0284c7", "CENA": "#e2e8f0", "HIELO": "#e0f2fe", "SURF": "#3b82f6", "UNIPRAIAS": "#10b981", "BETO": "#ec4899", "BARCO": "#8b5cf6", "SUNSET": "#f59e0b", "CRISTO": "#fcd34d", "MULTIPARQUE": "#22c55e", "PARADOR": "#f97316"}
            es_mix = getattr(f, 'es_mix_evento', False)
            if es_mix:
                color = "#f97316"  # Naranja Mix
            elif f.con_alcohol:
                color = "red"
            else:
                color = color_map.get(f.evento.tipo, "gray")
            # Bienvenida como temática de disco → color violeta
            if f.tematica and f.tematica.nombre.strip().lower() == "bienvenida":
                color = "#a855f7"
            text_color = "black" if color in ("yellow", "#e2e8f0", "#e0f2fe", "#f59e0b", "#fcd34d") else "white"
            if f.es_privado:
                color = "#ede9fe"
                text_color = "#4c1d95"

            # Calcular ocupación solo para esta empresa
            pax_empresa = 0
            turnos_empresa = 0
            empresa_ids_set = {emp.id for emp in empresas}
            if f.evento.tipo == "HIELO":
                turnos_empresa = sum(1 for a in f.asignaciones if a.grupo and a.grupo.empresa_id in empresa_ids_set)
                for a in f.asignaciones:
                    if a.grupo and a.grupo.empresa_id in empresa_ids_set:
                        if getattr(a, "pax_asignados", None) is not None:
                            pax_empresa += a.pax_asignados
                        else:
                            pax_empresa += a.grupo.cantidad_pax
                titulo_portal = f"{f.evento.nombre} ({pax_empresa} PAX - {turnos_empresa} Turnos)"
            else:
                for a in f.asignaciones:
                    if a.grupo and a.grupo.empresa_id in empresa_ids_set:
                        if getattr(a, "pax_asignados", None) is not None:
                            pax_empresa += a.pax_asignados
                        else:
                            pax_empresa += a.grupo.cantidad_pax
                titulo_portal = f"{f.evento.nombre} ({pax_empresa} PAX)"

            # Horario personalizado
            horario_personalizado = None
            if len(empresas) == 1:
                horario_personalizado = db.query(models.HorarioEmpresa).filter(
                    models.HorarioEmpresa.fecha_evento_id == f.id,
                    models.HorarioEmpresa.empresa_id == empresas[0].id
                ).first()

            if horario_personalizado:
                titulo_portal += f" - {horario_personalizado.horario}"
                if horario_personalizado.nota:
                    titulo_portal += f" ({horario_personalizado.nota})"
            elif getattr(f, "horario", None):
                titulo_portal += f" - {f.horario}"

            if f.tematica:
                titulo_portal += f"\n{f.tematica.nombre}"
            
            titulo_extra = ""
            if f.es_privado and f.empresa_privada:
                titulo_extra = f"\nPrivado: {f.empresa_privada.nombre}"


            events.append({
                "id": f"id-{f.id}",
                "resourceId": f"servicio-{f.evento.tipo}",
                "start": f.fecha,
                "end": f.fecha + timedelta(days=1),
                "title": titulo_portal + titulo_extra, 
                "backgroundColor": color,
                "textColor": text_color,
                "extendedProps": {
                    "tipo": "global_readonly",
                    "nombre_evento": f.evento.nombre,
                    "evento_tipo": f.evento.tipo.upper(),
                    "con_alcohol": bool(f.con_alcohol),
                    "es_mix_evento": bool(es_mix),
                    "es_privado": bool(f.es_privado),
                }
            })

    nombre_empresa_display = empresas[0].nombre if len(empresas) == 1 else ("Todas las empresas" if (link_personalizado and link_personalizado.empresas_ids == "*") else f"{len(empresas)} Empresas")

    return {
        "resources": resources,
        "events": events,
        "serviciosGlobales": list(servicios_globales.values()),
        "empresaNombre": nombre_empresa_display,
        "esPersonalizado": bool(link_personalizado),
        "linkInfo": {
            "nombre": link_personalizado.nombre,
            "servicios": list(servicios_permitidos) if servicios_permitidos else [],
            "incluirVouchers": bool(link_personalizado.incluir_vouchers),
            "empresas": [{"id": e.id, "nombre": e.nombre} for e in empresas],
            "todasLasEmpresas": bool(link_personalizado.empresas_ids == "*"),
        } if link_personalizado else None
    }


# =========================================================
# ASIGNAR EVENTO A GRUPO
# =========================================================
@router.post("/grupo/{grupo_id}/asignar")
def asignar_evento(grupo_id: int, body: AsignarEventoBody, db: Session = Depends(get_db)):

    fecha = body.fecha
    evento_id = body.evento_id

    grupo_obj = db.get(models.Grupo, grupo_id)
    if not grupo_obj:
        raise HTTPException(404, "Grupo no encontrado")
    grupo = cast(Any, grupo_obj)

    limite_salida = (grupo.fecha_salida + timedelta(days=1)) if getattr(grupo, 'zacarias_ultimo_dia', False) else grupo.fecha_salida

    # Obtener evento a asignar
    if body.fecha_evento_id:
        nuevo_evento_fecha = db.get(models.FechaEvento, body.fecha_evento_id)
    else:
        nuevo_evento_fecha = db.query(models.FechaEvento) \
            .filter_by(evento_id=evento_id, fecha=fecha).first()

    base_evento = None
    if not nuevo_evento_fecha:
        # Si no existe la fecha de evento global, la creamos automáticamente para facilitar el flujo
        base_evento = db.get(models.Evento, evento_id)
        if not base_evento:
            raise HTTPException(400, "El tipo de evento base no existe")

    tipo_nuevo = (
        (nuevo_evento_fecha.evento.tipo if nuevo_evento_fecha and nuevo_evento_fecha.evento else (base_evento.tipo if base_evento else "")) or ""
    ).upper()

    # Validación de estadía estricta:
    # Solo Zacarías puede asignarse el día de salida si el grupo tiene zacarias_ultimo_dia habilitado.
    es_zacarias_salida = (
        tipo_nuevo == "ZACARIAS"
        and bool(getattr(grupo, 'zacarias_ultimo_dia', False))
        and fecha == grupo.fecha_salida
    )

    if not es_zacarias_salida and not (grupo.fecha_entrada <= fecha < grupo.fecha_salida):
        raise HTTPException(
            400,
            f"Fuera de estadía: la fecha {fecha} no corresponde a la estadía del grupo ({grupo.fecha_entrada} a {grupo.fecha_salida})"
        )

    if not nuevo_evento_fecha:
        nuevo_evento_fecha = models.FechaEvento(
            evento_id=evento_id,
            fecha=fecha,
            con_alcohol=False,
            es_privado=False,
            horario=body.horario.strip() if body.horario else None,
        )
        db.add(nuevo_evento_fecha)
        db.commit()
        db.refresh(nuevo_evento_fecha)
    elif body.horario and not nuevo_evento_fecha.horario:
        nuevo_evento_fecha.horario = body.horario.strip()
        db.commit()

    if nuevo_evento_fecha.es_privado:
        if not nuevo_evento_fecha.empresa_privada_id:
            raise HTTPException(400, "Este evento privado no tiene empresa asociada")
        if grupo.empresa_id != nuevo_evento_fecha.empresa_privada_id:
            raise HTTPException(400, "Evento privado reservado para otra empresa")

    tipo_nuevo = nuevo_evento_fecha.evento.tipo

    # Validacion Alcohol (Solo para DISCOS)
    if tipo_nuevo == "DISCO":
        es_mix_evento = getattr(nuevo_evento_fecha, 'es_mix_evento', False)
        es_mix_grupo = getattr(grupo, 'es_mix_grupo', False)

        if es_mix_evento:
            # Evento MIX: acepta tanto grupos con como sin alcohol, y también grupos mix
            pass  # Sin restricción de alcohol
        elif nuevo_evento_fecha.con_alcohol:
            # Evento CON ALCOHOL: solo acepta grupos con alcohol o mix
            if not grupo.permite_alcohol and not es_mix_grupo:
                raise HTTPException(400, "El grupo no admite eventos con alcohol")
        else:
            # Evento SIN ALCOHOL: solo acepta grupos sin alcohol o mix
            if grupo.permite_alcohol and not es_mix_grupo:
                raise HTTPException(400, "El grupo con alcohol debe asistir a eventos con alcohol")
            
        # NUEVA VALIDACION: Capacidad de compras DISCO (incluye opcionales)
        # Contar cuantas asignaciones de tipo DISCO tiene ya el grupo dentro de su estadía
        discos_asignadas_count = db.query(func.count(func.distinct(models.Asignacion.id)))\
            .join(models.FechaEvento)\
            .join(models.Evento)\
            .filter(models.Asignacion.grupo_id == grupo_id)\
            .filter(models.FechaEvento.fecha >= grupo.fecha_entrada)\
            .filter(models.FechaEvento.fecha < grupo.fecha_salida)\
            .filter(models.Evento.tipo == "DISCO")\
            .scalar() or 0

        discos_incluidas = grupo.discos_compradas or 0
        discos_opcionales = getattr(grupo, "discos_opcionales", 0) or 0
        total_discos_permitidas = discos_incluidas + discos_opcionales
            
        if discos_asignadas_count >= total_discos_permitidas:
             raise HTTPException(
                 400,
                 f"El grupo ya agotó sus discos: {discos_asignadas_count} asignadas de {total_discos_permitidas} ({discos_incluidas} incluidas + {discos_opcionales} opcionales)"
             )

    # Validaciones de servicios contratados
    # Si viene marcado como es_opcional, se permite vender/asignar como servicio opcional.
    if not body.es_opcional:
        if tipo_nuevo == "PARQUE" and not grupo.parque_acceso:
            raise HTTPException(400, "El grupo no tiene acceso a PARQUE (marcar como opcional si fue vendida)")

        if tipo_nuevo == "CENA" and not getattr(grupo, "cena_velas", False):
            raise HTTPException(400, "El grupo no tiene Cena de Velas (marcar como opcional si fue vendida)")

        if tipo_nuevo == "CAMPAMENTO" and not getattr(grupo, "campamento_acceso", False):
            raise HTTPException(400, "El grupo no tiene acceso a CAMPAMENTO AMERICANO (marcar como opcional si fue vendida)")

        if tipo_nuevo == "ZACARIAS":
            tiene_acceso_zac = getattr(grupo, "zacarias_acceso", False) or (fecha == grupo.fecha_salida and getattr(grupo, "zacarias_ultimo_dia", False))
            if not tiene_acceso_zac:
                raise HTTPException(400, "El grupo no tiene acceso a ZACARIAS (marcar como opcional si fue vendida)")

        if tipo_nuevo == "POOL" and not grupo.pool_acceso:
            raise HTTPException(400, "El grupo no tiene acceso a POOL (marcar como opcional si fue vendida)")

        if tipo_nuevo == "SURF" and not getattr(grupo, "surf_acceso", False):
            raise HTTPException(400, "El grupo no tiene acceso a SURF (marcar como opcional si fue vendida)")
        if tipo_nuevo == "UNIPRAIAS" and not getattr(grupo, "unipraias_acceso", False):
            raise HTTPException(400, "El grupo no tiene acceso a PARQUE UNIPRAIAS (marcar como opcional si fue vendida)")
        if tipo_nuevo == "BETO" and not getattr(grupo, "beto_acceso", False):
            raise HTTPException(400, "El grupo no tiene acceso a BETO CARRERO (marcar como opcional si fue vendida)")
        if tipo_nuevo == "BARCO" and not getattr(grupo, "barco_acceso", False):
            raise HTTPException(400, "El grupo no tiene acceso a BARCO PIRATA (marcar como opcional si fue vendida)")
        if tipo_nuevo == "CRISTO" and not getattr(grupo, "cristo_acceso", False):
            raise HTTPException(400, "El grupo no tiene acceso a CRISTO LUZ (marcar como opcional si fue vendida)")
        if tipo_nuevo == "SUNSET" and not getattr(grupo, "sunset_acceso", False):
            raise HTTPException(400, "El grupo no tiene acceso a SUNSET (marcar como opcional si fue vendida)")
        if tipo_nuevo == "MULTIPARQUE" and not getattr(grupo, "multiparque_acceso", False):
            raise HTTPException(400, "El grupo no tiene acceso a MULTIPARQUE (marcar como opcional si fue vendida)")
        if tipo_nuevo == "PARADOR" and not getattr(grupo, "parador_acceso", False):
            raise HTTPException(400, "El grupo no tiene acceso a PARADOR (marcar como opcional si fue vendida)")

        if tipo_nuevo == "HIELO" and not grupo.bar_hielo:
            raise HTTPException(400, "El grupo no tiene Bar de Hielo (marcar como opcional si fue vendida)")

    # =========================================================
    # LÓGICA ESPECIAL: BAR DE HIELO (POR TURNOS SEGÚN CAPACIDAD)
    # =========================================================
    if tipo_nuevo == "HIELO":
        existentes_hielo = db.query(models.Asignacion) \
            .join(models.FechaEvento) \
            .join(models.Evento) \
            .filter(models.Asignacion.grupo_id == grupo_id) \
            .filter(models.FechaEvento.fecha == fecha) \
            .filter(models.Evento.tipo == "HIELO") \
            .count()

        if existentes_hielo > 0:
            raise HTTPException(400, "El grupo ya tiene Bar de Hielo asignado ese día")

        capacidad_turno = nuevo_evento_fecha.evento.capacidad_maxima or 90

        # Si se vendió como opcional con PAX específico, usar esa cantidad
        if body.es_opcional and body.pax_opcional and body.pax_opcional > 0:
            pax_total = body.pax_opcional
            grupo.pagantes_finales_hielo = body.pax_opcional
        else:
            pax_total = grupo.cantidad_pax or 0

        if pax_total <= 0:
            raise HTTPException(400, "El grupo no tiene PAX cargados")

        turnos = math.ceil(pax_total / capacidad_turno)
        restante = pax_total
        asignaciones = []
        for _ in range(turnos):
            pax_turno = min(capacidad_turno, restante)
            restante -= pax_turno
            asignaciones.append(models.Asignacion(
                grupo_id=grupo_id,
                fecha_evento_id=nuevo_evento_fecha.id,
                pax_asignados=pax_turno,
                es_opcional=bool(body.es_opcional)
            ))

        db.add_all(asignaciones)
        db.commit()

        return {"ok": True, "turnos": turnos}


    # Buscar asignaciones existente en el mismo día
    asignaciones_existentes = db.query(models.Asignacion) \
        .join(models.FechaEvento) \
        .filter(
            models.Asignacion.grupo_id == grupo_id,
            models.FechaEvento.fecha == fecha
        ).all()

    # Validar lógica: NO dos discos el mismo día
    for asig in asignaciones_existentes:
        tipo_existente = asig.fecha_evento.evento.tipo
        
        if tipo_nuevo == "DISCO" and tipo_existente == "DISCO":
            raise HTTPException(400, "El grupo ya tiene una DISCO asignada ese día")

    # Si pasa validación, determinar si es opcional vendida
    es_opc_final = False
    if body.es_opcional:
        es_opc_final = True
    elif tipo_nuevo == "DISCO" and discos_asignadas_count >= (grupo.discos_compradas or 0):
        # Superó las incluidas pero estaba dentro del cupo con opcionales -> se marca opcional automáticamente
        es_opc_final = True

    # Si pasa validación, crear
    asignacion = models.Asignacion(
        grupo_id=grupo_id,
        fecha_evento_id=nuevo_evento_fecha.id,
        es_opcional=es_opc_final
    )
    _aplicar_opcional_asignacion(
        asig=asignacion,
        grupo=grupo,
        tipo_servicio=tipo_nuevo,
        es_opcional=es_opc_final,
        pax_opcional=body.pax_opcional,
        pax_opc_est=body.pax_opcional_estudiantes,
        pax_opc_pdr=body.pax_opcional_padres,
        pax_opc_gui=body.pax_opcional_guias,
        db=db,
        copiar_de_grupo_si_vacio=True,
    )

    db.add(asignacion)
    db.commit()

    # NOTIFICACIÓN DESACTIVADA TEMPORALMENTE (Asignaciones individuales a grupos)
    # try:
    #     evento_nom = nuevo_evento_fecha.evento.nombre if nuevo_evento_fecha.evento else "Evento"
    #     grupo_nom = grupo.nombre if grupo else "Grupo"
    #     fecha_str = fecha.strftime('%d/%m/%Y') if hasattr(fecha, 'strftime') else str(fecha)
    #     notify_role(
    #         role=["equipo", "admin"],
    #         title=f"Asignación: {evento_nom}",
    #         body=f"{grupo_nom} asignado para el {fecha_str}.",
    #         url="/calendario"
    #     )
    # except Exception as e:
    #     print(f"Error notificando: {e}")

    return {"ok": True}


# =========================================================
# ELIMINAR ASIGNACION DE GRUPO
# =========================================================
@router.delete("/grupo/{grupo_id}/asignar")
def eliminar_asignacion(grupo_id: int, body: AsignarEventoBody, db: Session = Depends(get_db)):
    # Nota: Usamos body para recibir fecha y evento, o podriamos recibir solo fecha.
    
    fecha = body.fecha
    evento_id = body.evento_id

    # Buscar la fecha_evento especifica
    fecha_evt = db.query(models.FechaEvento).filter_by(evento_id=evento_id, fecha=fecha).first()
    if not fecha_evt:
         raise HTTPException(404, "Evento no encontrado en esa fecha")

    asignaciones = db.query(models.Asignacion).filter_by(
        grupo_id=grupo_id,
        fecha_evento_id=fecha_evt.id
    ).all()

    if not asignaciones:
        raise HTTPException(404, "Asignación no encontrada")

    for asig in asignaciones:
        db.delete(asig)

    # Si era Bar de Hielo opcional, limpiar también pagantes_finales_hielo del grupo si no le quedan otras asignaciones de hielo
    if fecha_evt.evento and (fecha_evt.evento.tipo or "").upper() == "HIELO":
        grupo = db.get(models.Grupo, grupo_id)
        if grupo:
            otras_asig_hielo = db.query(models.Asignacion).join(models.FechaEvento).join(models.Evento).filter(
                models.Asignacion.grupo_id == grupo_id,
                models.Evento.tipo == "HIELO",
                models.Asignacion.fecha_evento_id != fecha_evt.id
            ).first()
            if not otras_asig_hielo:
                grupo.pagantes_finales_hielo = None

    db.commit()

    # NOTIFICACIÓN DESACTIVADA TEMPORALMENTE (Asignaciones individuales a grupos)
    # try:
    #     evento_nom = fecha_evt.evento.nombre if (fecha_evt and fecha_evt.evento) else "Evento"
    #     grupo_obj = db.get(models.Grupo, grupo_id)
    #     grupo_nom = grupo_obj.nombre if grupo_obj else f"Grupo {grupo_id}"
    #     fecha_str = fecha.strftime('%d/%m/%Y') if hasattr(fecha, 'strftime') else str(fecha)
    #     notify_role(
    #         role=["equipo", "admin"],
    #         title=f"Baja de fecha: {evento_nom}",
    #         body=f"Se quitó asignación de {grupo_nom} el día {fecha_str}.",
    #         url="/calendario"
    #     )
    # except Exception as e:
    #     print(f"Error notificando: {e}")

    return {"ok": True}


# =========================================================
# EDITAR / ELIMINAR ASIGNACIÓN DIRECTA
# =========================================================
@router.put("/asignacion/{asignacion_id}")
def actualizar_asignacion(asignacion_id: int, body: EditarAsignacionBody, db: Session = Depends(get_db)):
    asig = db.get(models.Asignacion, asignacion_id)
    if not asig:
        raise HTTPException(404, "Asignación no encontrada")

    tipo = (asig.fecha_evento.evento.tipo or "").upper() if (asig.fecha_evento and asig.fecha_evento.evento) else ""
    grupo = asig.grupo

    # Tratamiento especial para Bar de Hielo (maneja turnos por capacidad)
    if tipo == "HIELO":
        fecha_evento_id = asig.fecha_evento_id
        capacidad_turno = (asig.fecha_evento.evento.capacidad_maxima or 90) if (asig.fecha_evento and asig.fecha_evento.evento) else 90

        if body.es_opcional and body.pax_opcional and body.pax_opcional > 0:
            pax_total = body.pax_opcional
            if grupo:
                grupo.pagantes_finales_hielo = body.pax_opcional
        else:
            pax_total = (grupo.cantidad_pax or 0) if grupo else (asig.pax_asignados or 0)
            if grupo and (not body.es_opcional or body.pax_opcional == 0):
                grupo.pagantes_finales_hielo = None

        turnos_necesarios = max(1, math.ceil(pax_total / capacidad_turno)) if pax_total > 0 else 1

        # Obtener todas las asignaciones existentes de hielo de este grupo en esta fecha_evento
        asigs_existentes = db.query(models.Asignacion).filter_by(
            grupo_id=asig.grupo_id,
            fecha_evento_id=fecha_evento_id
        ).all()

        restante = pax_total
        primera_asig = None

        # Actualizar las asignaciones existentes in-place (evita violar FK de vouchers)
        for i in range(turnos_necesarios):
            pax_turno = min(capacidad_turno, restante)
            restante -= pax_turno
            if i < len(asigs_existentes):
                # Reusar asignación existente
                a_upd = asigs_existentes[i]
                a_upd.pax_asignados = pax_turno if body.es_opcional else None
                a_upd.es_opcional = bool(body.es_opcional)
                if primera_asig is None:
                    primera_asig = a_upd
            else:
                # Crear turno adicional solo si aumentó la cantidad
                nueva_asig = models.Asignacion(
                    grupo_id=asig.grupo_id,
                    fecha_evento_id=fecha_evento_id,
                    pax_asignados=pax_turno if body.es_opcional else None,
                    es_opcional=bool(body.es_opcional)
                )
                db.add(nueva_asig)
                if primera_asig is None:
                    primera_asig = nueva_asig

        # Si hay más asignaciones existentes que turnos necesarios, eliminar el exceso
        # Solo se eliminan las que no tienen vouchers asociados
        for i in range(turnos_necesarios, len(asigs_existentes)):
            sobrante = asigs_existentes[i]
            tiene_voucher = db.query(models.Voucher).filter_by(asignacion_id=sobrante.id).first()
            if not tiene_voucher:
                db.delete(sobrante)
            else:
                # Si tiene voucher, simplemente actualizar sus campos en lugar de borrar
                sobrante.pax_asignados = None
                sobrante.es_opcional = bool(body.es_opcional)

        db.commit()
        if primera_asig:
            db.refresh(primera_asig)
            return {
                "ok": True,
                "asignacion_id": primera_asig.id,
                "es_opcional": primera_asig.es_opcional,
                "pax_opcional": primera_asig.pax_asignados,
            }
        return {"ok": True}

    _aplicar_opcional_asignacion(
        asig=asig,
        grupo=grupo,
        tipo_servicio=tipo,
        es_opcional=bool(body.es_opcional),
        pax_opcional=body.pax_opcional,
        pax_opc_est=body.pax_opcional_estudiantes,
        pax_opc_pdr=body.pax_opcional_padres,
        pax_opc_gui=body.pax_opcional_guias,
        db=db,
        copiar_de_grupo_si_vacio=False,
    )

    db.commit()
    db.refresh(asig)
    return {
        "ok": True,
        "asignacion_id": asig.id,
        "es_opcional": asig.es_opcional,
        "pax_opcional": asig.pax_asignados,
        "pax_opcional_estudiantes": asig.estudiantes_asignados,
        "pax_opcional_padres": asig.padres_asignados,
        "pax_opcional_guias": asig.guias_asignados,
    }


@router.delete("/asignacion/{asignacion_id}")
def eliminar_asignacion_por_id(asignacion_id: int, db: Session = Depends(get_db)):
    asig = db.get(models.Asignacion, asignacion_id)
    if not asig:
        raise HTTPException(404, "Asignación no encontrada")
    db.delete(asig)
    db.commit()
    return {"ok": True}


# =========================================================
# EDITAR FECHA EVENTO GLOBAL
# =========================================================
@router.put("/fecha/{fecha_evento_id}")
def editar_fecha_evento(fecha_evento_id: int, body: EditarFechaEventoBody, db: Session = Depends(get_db)):
    f_obj = db.get(models.FechaEvento, fecha_evento_id)
    if not f_obj:
        raise HTTPException(404, "FechaEvento no encontrada")
    f = cast(Any, f_obj)

    # Guardar valores previos para la notificación y validación
    antigua_fecha = f.fecha
    antiguo_horario = f.horario
    antigua_tematica_id = f.tematica_id
    antiguo_con_alcohol = f.con_alcohol
    antiguo_es_mix = getattr(f, 'es_mix_evento', False)
    antiguo_es_privado = getattr(f, 'es_privado', False)
    antigua_empresa_privada_id = getattr(f, 'empresa_privada_id', None)
    antiguo_evento_nom = f.evento.nombre if f.evento else "Evento"

    # Actualizar campos
    setattr(f, "evento_id", body.evento_id)
    if body.fecha_nueva:
        setattr(f, "fecha", body.fecha_nueva)
    setattr(f, "con_alcohol", body.con_alcohol)
    setattr(f, "es_mix_evento", body.es_mix_evento)
    setattr(f, "tematica_id", body.tematica_id)
    setattr(f, "horario", body.horario)
    setattr(f, "show", body.show)
    setattr(f, "animador", body.animador)
    setattr(f, "cantidad_cajas", body.cantidad_cajas)
    setattr(f, "cantidad_seguridad", body.cantidad_seguridad)
    setattr(f, "cantidad_limpieza", body.cantidad_limpieza)
    setattr(f, "cantidad_ambulancias", body.cantidad_ambulancias)

    # Solo cambiar es_privado/empresa_privada_id si hay un cambio real
    # NO borrar asignaciones al marcar como privado
    if body.es_privado:
        if not body.empresa_privada_id:
            raise HTTPException(400, "Selecciona una empresa para eventos privados")
        empresa = db.get(models.Empresa, body.empresa_privada_id)
        if not empresa:
            raise HTTPException(400, "Empresa no válida")
        setattr(f, "es_privado", True)
        setattr(f, "empresa_privada_id", body.empresa_privada_id)
    else:
        # Si se está quitando lo privado, verificar que no haya grupos de otras empresas
        if f.es_privado and f.empresa_privada_id:
            for asig in f.asignaciones:
                if asig.grupo and asig.grupo.empresa_id != f.empresa_privada_id:
                    raise HTTPException(400, "Hay grupos de otra empresa asignados. Eliminá esas asignaciones antes de quitar lo privado.")
        setattr(f, "es_privado", False)
        setattr(f, "empresa_privada_id", None)

    # Lógica: Si cambia el estado de alcohol, quitar grupos incompatibles
    nuevo_es_mix = getattr(f, 'es_mix_evento', False)
    estado_cambio = (f.con_alcohol != antiguo_con_alcohol) or (nuevo_es_mix != antiguo_es_mix)
    if estado_cambio:
        for asig in f.asignaciones:
            es_mix_g = getattr(asig.grupo, 'es_mix_grupo', False)
            if nuevo_es_mix:
                # Ahora es MIX → acepta todos, no quitar nadie
                pass
            elif f.con_alcohol:
                # Ahora es CON ALCOHOL → quitar grupos que NO admiten alcohol y no son mix
                if not asig.grupo.permite_alcohol and not es_mix_g:
                    db.delete(asig)
            else:
                # Ahora es SIN ALCOHOL → quitar grupos que SÍ tienen alcohol y no son mix
                if asig.grupo.permite_alcohol and not es_mix_g:
                    db.delete(asig)

    db.commit()

    db.refresh(f)
    try:
        nueva_fecha = f.fecha
        nuevo_evento_nom = f.evento.nombre if f.evento else antiguo_evento_nom

        antigua_fecha_str = format_fecha_humana(antigua_fecha)
        nueva_fecha_str = format_fecha_humana(nueva_fecha)
        nueva_fecha_iso = format_fecha_iso(nueva_fecha)

        cambio_de_fecha = (antigua_fecha_str != nueva_fecha_str)

        cambios = []
        if cambio_de_fecha:
            cambios.append(f"Nueva fecha: {nueva_fecha_str} (antes {antigua_fecha_str})")
        if (body.horario or "").strip() != (antiguo_horario or "").strip():
            cambios.append(f"Horario: {body.horario or 'Sin horario'}")
        if body.tematica_id != antigua_tematica_id:
            nueva_tematica = f.tematica.nombre if f.tematica else "Sin temática"
            cambios.append(f"Temática: {nueva_tematica}")
        if (body.con_alcohol != antiguo_con_alcohol) or (getattr(body, "es_mix_evento", False) != antiguo_es_mix):
            if getattr(body, "es_mix_evento", False):
                cambios.append("Mix (pulsera)")
            elif body.con_alcohol:
                cambios.append("Con alcohol")
            else:
                cambios.append("Sin alcohol")
        if body.es_privado != antiguo_es_privado or body.empresa_privada_id != antigua_empresa_privada_id:
            if body.es_privado:
                emp_nom = f.empresa_privada.nombre if f.empresa_privada else "Empresa"
                cambios.append(f"Privado ({emp_nom})")
            else:
                cambios.append("Público")

        if not cambios:
            cambios.append("Se actualizaron detalles")

        if cambio_de_fecha:
            title = f"✏️ Cambio de fecha: {nuevo_evento_nom}"
            body_text = f"{nuevo_evento_nom}: " + " | ".join(cambios)
        else:
            title = f"✏️ Modificación: {nuevo_evento_nom} ({nueva_fecha_str})"
            body_text = f"Día {nueva_fecha_str}: " + " | ".join(cambios)

        notify_role(
            role=["equipo", "admin"],
            title=title,
            body=body_text,
            url=f"/calendario?fecha={nueva_fecha_iso}"
        )
    except Exception as e:
        print(f"Error notificando: {e}")

    return {"ok": True}


# =========================================================
# ELIMINAR FECHA EVENTO GLOBAL
# =========================================================
@router.delete("/fecha/{fecha_evento_id}")
def eliminar_fecha_evento_global(fecha_evento_id: int, db: Session = Depends(get_db)):
    f = db.get(models.FechaEvento, fecha_evento_id)
    if not f:
        raise HTTPException(404, "FechaEvento no encontrada")

    # Borrar asistencias reales, vouchers y asignaciones asociadas primero (Cascade manual por seguridad)
    db.query(models.AsistenciaReal).filter(models.AsistenciaReal.fecha_evento_id == f.id).delete(synchronize_session=False)
    asignaciones_ids = [a.id for a in db.query(models.Asignacion.id).filter_by(fecha_evento_id=f.id).all()]
    if asignaciones_ids:
        db.query(models.Voucher).filter(models.Voucher.asignacion_id.in_(asignaciones_ids)).delete(synchronize_session=False)
        db.query(models.Asignacion).filter(models.Asignacion.id.in_(asignaciones_ids)).delete(synchronize_session=False)

    evento_nombre = f.evento.nombre if f.evento else "Evento"
    fecha_str = format_fecha_humana(f.fecha)
    fecha_iso = format_fecha_iso(f.fecha)

    db.delete(f)
    db.commit()

    try:
        notify_role(
            role=["equipo", "admin"],
            title=f"❌ Fecha cancelada: {evento_nombre} ({fecha_str})",
            body=f"Se canceló la fecha del {fecha_str} para {evento_nombre}.",
            url=f"/calendario?fecha={fecha_iso}"
        )
    except Exception as e:
        print(f"Error notificando: {e}")

    return {"ok": True}


# =========================================================
# HORARIOS INDIVIDUALES POR EMPRESA
# El admin puede asignar un horario específico a una empresa
# para que lo vea solo en su portal.
# =========================================================

class HorarioEmpresaBody(BaseModel):
    empresa_id: int
    horario: str
    nota: Optional[str] = None


@router.get("/fecha/{fecha_evento_id}/horarios-empresa")
def listar_horarios_empresa(fecha_evento_id: int, db: Session = Depends(get_db)):
    """Lista los horarios personalizados de todas las empresas para una fecha de evento."""
    f = db.get(models.FechaEvento, fecha_evento_id)
    if not f:
        raise HTTPException(404, "FechaEvento no encontrada")

    horarios = db.query(models.HorarioEmpresa).filter(
        models.HorarioEmpresa.fecha_evento_id == fecha_evento_id
    ).all()

    return [
        {
            "id": h.id,
            "empresa_id": h.empresa_id,
            "empresa_nombre": h.empresa.nombre if h.empresa else "",
            "fecha_evento_id": h.fecha_evento_id,
            "horario": h.horario,
            "nota": h.nota,
        }
        for h in horarios
    ]


@router.post("/fecha/{fecha_evento_id}/horarios-empresa")
def crear_horario_empresa(fecha_evento_id: int, body: HorarioEmpresaBody, db: Session = Depends(get_db)):
    """Crea o actualiza el horario de una empresa para una fecha de evento."""
    f = db.get(models.FechaEvento, fecha_evento_id)
    if not f:
        raise HTTPException(404, "FechaEvento no encontrada")

    empresa = db.get(models.Empresa, body.empresa_id)
    if not empresa:
        raise HTTPException(404, "Empresa no encontrada")

    # Buscar si ya existe
    existente = db.query(models.HorarioEmpresa).filter(
        models.HorarioEmpresa.fecha_evento_id == fecha_evento_id,
        models.HorarioEmpresa.empresa_id == body.empresa_id
    ).first()

    if existente:
        existente.horario = body.horario
        existente.nota = body.nota
    else:
        nuevo = models.HorarioEmpresa(
            empresa_id=body.empresa_id,
            fecha_evento_id=fecha_evento_id,
            horario=body.horario,
            nota=body.nota,
        )
        db.add(nuevo)

    db.commit()
    return {"ok": True}


@router.delete("/horario-empresa/{horario_id}")
def eliminar_horario_empresa(horario_id: int, db: Session = Depends(get_db)):
    """Elimina un horario individual de empresa."""
    h = db.get(models.HorarioEmpresa, horario_id)
    if not h:
        raise HTTPException(404, "Horario no encontrado")
    db.delete(h)
    db.commit()
    return {"ok": True}


@router.get("/fecha/{fecha_evento_id}/empresas-asignadas")
def listar_empresas_asignadas(fecha_evento_id: int, db: Session = Depends(get_db)):
    """Lista las empresas y grupos asignados a una fecha de evento (para mostrar al admin)."""
    f = db.get(models.FechaEvento, fecha_evento_id)
    if not f:
        raise HTTPException(404, "FechaEvento no encontrada")

    asignaciones_validas = [
        a for a in f.asignaciones
        if asignacion_valida_en_fecha(a, f.fecha, f.evento)
    ]

    # Agrupar por empresa
    empresas_map: dict = {}
    for asig in asignaciones_validas:
        if not asig.grupo or not asig.grupo.empresa:
            continue
        g = asig.grupo
        emp = g.empresa
        if emp.id not in empresas_map:
            empresas_map[emp.id] = {
                "empresa_id": emp.id,
                "empresa_nombre": emp.nombre,
                "grupos": []
            }
        es_opc_asig = bool(getattr(asig, "es_opcional", False))
        tipo_f = (f.evento.tipo or "").upper() if f.evento else ""
        if es_opc_asig:
            o_est, o_pdr, o_gui, o_tot, tiene_d = _extraer_desglose_opcional(asig, g, tipo_f)
            pax_mostrar = o_tot if o_tot is not None else g.cantidad_pax
        else:
            o_est, o_pdr, o_gui, tiene_d = g.cantidad_estudiantes or 0, g.cantidad_padres or 0, g.cantidad_guias or 0, True
            pax_mostrar = asig.pax_asignados if asig.pax_asignados is not None else g.cantidad_pax
        empresas_map[emp.id]["grupos"].append({
            "grupo_id": g.id,
            "grupo_nombre": g.nombre,
            "pax": pax_mostrar,
            "estudiantes": o_est,
            "padres": o_pdr,
            "guias": o_gui,
            "tiene_desglose": tiene_d,
            "es_opcional": es_opc_asig,
        })

    return list(empresas_map.values())


@router.get("/empresa/{empresa_id}/horarios")
def listar_horarios_de_empresa(empresa_id: int, db: Session = Depends(get_db)):
    """Lista todos los horarios personalizados de una empresa (para el panel de detalle)."""
    empresa = db.get(models.Empresa, empresa_id)
    if not empresa:
        raise HTTPException(404, "Empresa no encontrada")

    horarios = db.query(models.HorarioEmpresa).filter(
        models.HorarioEmpresa.empresa_id == empresa_id
    ).all()

    return [
        {
            "id": h.id,
            "fecha_evento_id": h.fecha_evento_id,
            "servicio_nombre": h.fecha_evento.evento.nombre if h.fecha_evento else "",
            "servicio_tipo": h.fecha_evento.evento.tipo if h.fecha_evento else "",
            "fecha": str(h.fecha_evento.fecha) if h.fecha_evento else "",
            "horario": h.horario,
            "nota": h.nota,
        }
        for h in horarios
    ]
