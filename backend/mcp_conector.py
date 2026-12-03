"""
Conector de Claude (servidor MCP) integrado al backend.

Permite que el equipo le pregunte a Claude desde el celular, la web o la computadora
("¿cuántos pax tiene PANAM?") y Claude consulte esta misma base de datos. Todo es SOLO LECTURA.

Se activa solo si existe la variable de entorno MCP_TOKEN (una clave secreta larga).
La dirección del conector queda:  https://<backend>.onrender.com/<MCP_TOKEN>/mcp
Si MCP_TOKEN no está configurada, el backend funciona exactamente igual que antes.
"""

import contextlib
import os
from datetime import date, datetime, timedelta
from decimal import Decimal
from typing import Optional

import anyio
from pydantic import BaseModel, Field
from sqlalchemy import inspect, text

from database import engine

MAX_FILAS = 500
TIMEOUT_MS = 15000
ES_POSTGRES = engine.dialect.name == "postgresql"

INSTRUCCIONES = """Base de datos del sistema de eventos de Camboriú Estudiantil (viajes de egresados a Balneário Camboriú).

Modelo de datos principal:
- empresas: agencias de viaje (ej. PANAM, WOLF). Columna `nombre`.
- grupos: cada grupo de viaje pertenece a una empresa (grupos.empresa_id -> empresas.id).
  PAX de un grupo = cantidad_estudiantes + cantidad_padres + cantidad_guias (usar COALESCE(...,0) en cada uno).
  fecha_entrada / fecha_salida: estadía del grupo. La temporada se toma del año de fecha_entrada salvo que se indique otra cosa.
  Columnas *_acceso / *_con_comida: servicios contratados (parque, campamento, zacarias, pool, surf, unipraias, beto, barco, cristo, sunset, quinta_comida, multiparque, parador).
  discos_compradas: cantidad de noches de disco. pagantes_finales_*: pagantes finales por servicio.
- eventos: servicios/lugares (tipo DISCO | PARQUE | POOL, ...) con capacidad_maxima.
- fechas_evento: cada día que abre un evento (evento_id, fecha, tematica_id, con_alcohol, es_privado).
- asignaciones: grupo asignado a una fecha de evento (grupo_id, fecha_evento_id, pax_asignados).
  Ocupación de una fecha = SUM(pax_asignados) (si es NULL usar el pax del grupo); capacidad libre = capacidad_maxima - ocupación.
- finanzas_empresa / precios_servicios_mensuales / pagos: precios por empresa y pagos recibidos.
- hoteles / reservas_hotel / pagos_hotel: hotelería por empresa.
- gastos_empresa: gastos operativos de la empresa (fecha, concepto, categoria, total_reales, total_dolares, origen_usd, observaciones). Para agregar un gasto cuando te lo pidan por chat, usá la herramienta `registrar_gasto`. Para consultar totales usá `consultar_sql` o las consultas habituales.
- asistencias_reales: planilla nocturna real firmada en puerta por los generales (fecha_evento_id, empresa_id, grupo_id, estudiantes_reales, padres_reales, staff_reales, total_real, firmado_por, observaciones, origen). Permite cruzar las 2 fuentes: la RESERVA (asignaciones) vs la GENTE QUE FUE REALMENTE (planilla firmada).

Cómo responder y cargar planillas nocturnas (fotos):
- Para preguntas por una empresa, usá primero `resumen_empresa` (busca por nombre parcial, sin importar mayúsculas).
- Cuando el usuario te suba una FOTO de la planilla firmada de un boliche/evento:
  1. Extraé de la imagen el boliche, la fecha, quiénes firmaron (`firmado_por`) y cada fila con empresa (y grupo si figura), chicos/estudiantes (`estudiantes_reales`), padres (`padres_reales`), staff/guías (`staff_reales`) y/o total (`total_real`) y observaciones.
  2. Llamá primero a `buscar_eventos_fecha` (con la fecha YYYY-MM-DD y/o nombre del boliche) para obtener el `fecha_evento_id` exacto y ver qué empresas tienen reserva esa noche.
  3. Usá `cargar_planilla_asistencia` pasando `fecha_evento_id`, la lista de `registros` y `firmado_por`. Si el usuario pide reemplazar toda la planilla de esa noche, pasá `reemplazar_existentes=True`.
  4. Mostrá el resultado comparando por empresa: **Reservado vs Real (Planilla) vs Diferencia**.
- Para consultar comparativas de reserva vs asistencia real para liquidaciones, usá `comparativa_asistencia`.
- Para el resto, `consultar_sql` con SELECT (PostgreSQL). Comparar nombres con ILIKE '%texto%'.
- Si dudás de una columna, usá `esquema`.
- Para registrar un nuevo gasto cuando el usuario lo indique en el chat, usá `registrar_gasto`.
- Respondé en español, con el dato concreto primero y breve detalle después.
- No muestres codigo_acceso de empresas ni token de vouchers: son credenciales."""


def _valor(v):
    if isinstance(v, Decimal):
        return int(v) if v == v.to_integral_value() else float(v)
    if isinstance(v, (date, datetime)):
        return v.isoformat()
    if isinstance(v, (bytes, memoryview)):
        return "<binario>"
    return v


def _ejecutar(consulta, params=None, limite=MAX_FILAS):
    """Ejecuta en una transacción de solo lectura y siempre hace rollback."""
    with engine.connect() as conn:
        if ES_POSTGRES:
            conn.exec_driver_sql("SET TRANSACTION READ ONLY")
            conn.exec_driver_sql(f"SET LOCAL statement_timeout = {TIMEOUT_MS}")
        try:
            if params is None:
                # SQL libre: se pasa tal cual al driver, sin parámetros, para que '%' (ILIKE '%x%') funcione
                cur = conn.connection.cursor()
                cur.execute(consulta)
                if cur.description is None:
                    return {"columnas": [], "filas": [], "total": 0}
                columnas = [d[0] for d in cur.description]
                filas = cur.fetchmany(limite + 1)
                cur.close()
            else:
                res = conn.execute(text(consulta), params)
                if not res.returns_rows:
                    return {"columnas": [], "filas": [], "total": 0}
                columnas = list(res.keys())
                filas = res.fetchmany(limite + 1)
        finally:
            conn.rollback()
    salida = {
        "columnas": columnas,
        "filas": [dict(zip(columnas, map(_valor, f))) for f in filas[:limite]],
    }
    salida["total"] = len(salida["filas"])
    if len(filas) > limite:
        salida["aviso"] = f"Se muestran solo las primeras {limite} filas. Usá SUM/COUNT/GROUP BY o filtros."
    return salida


def _esquema():
    insp = inspect(engine)
    tablas = []
    for nombre in sorted(insp.get_table_names()):
        fks = [
            f"{', '.join(fk['constrained_columns'])} -> {fk['referred_table']}.{', '.join(fk['referred_columns'])}"
            for fk in insp.get_foreign_keys(nombre)
        ]
        tablas.append({
            "tabla": nombre,
            "columnas": [f"{c['name']} ({c['type']})" for c in insp.get_columns(nombre)],
            "relaciones": fks,
        })
    return {"tablas": tablas}


SQL_RESUMEN = """
SELECT e.nombre AS empresa,
       COUNT(g.id) AS grupos,
       COALESCE(SUM(COALESCE(g.cantidad_estudiantes,0)),0) AS estudiantes,
       COALESCE(SUM(COALESCE(g.cantidad_padres,0)),0) AS padres,
       COALESCE(SUM(COALESCE(g.cantidad_guias,0)),0) AS guias,
       COALESCE(SUM(COALESCE(g.cantidad_estudiantes,0) + COALESCE(g.cantidad_padres,0) + COALESCE(g.cantidad_guias,0)),0) AS pax_totales,
       MIN(g.fecha_entrada) AS primera_entrada,
       MAX(g.fecha_salida) AS ultima_salida
FROM empresas e
LEFT JOIN grupos g ON g.empresa_id = e.id
WHERE LOWER(e.nombre) LIKE :patron
GROUP BY e.id, e.nombre
ORDER BY e.nombre
"""

SQL_GRUPOS = """
SELECT g.nombre AS grupo, g.fecha_entrada, g.fecha_salida,
       COALESCE(g.cantidad_estudiantes,0) AS estudiantes,
       COALESCE(g.cantidad_padres,0) AS padres,
       COALESCE(g.cantidad_guias,0) AS guias,
       COALESCE(g.cantidad_estudiantes,0) + COALESCE(g.cantidad_padres,0) + COALESCE(g.cantidad_guias,0) AS pax
FROM grupos g JOIN empresas e ON e.id = g.empresa_id
WHERE LOWER(e.nombre) LIKE :patron
ORDER BY g.fecha_entrada, g.nombre
"""


def _resumen_empresa(nombre, anio):
    params = {"patron": f"%{nombre.strip().lower()}%"}
    resumen, grupos = SQL_RESUMEN, SQL_GRUPOS
    if anio:
        filtro = " AND EXTRACT(YEAR FROM g.fecha_entrada) = :anio" if ES_POSTGRES else " AND strftime('%Y', g.fecha_entrada) = :anio"
        params["anio"] = anio if ES_POSTGRES else str(anio)
        resumen = resumen.replace("LEFT JOIN grupos g ON g.empresa_id = e.id", "LEFT JOIN grupos g ON g.empresa_id = e.id" + filtro)
        grupos = grupos.replace("WHERE LOWER(e.nombre) LIKE :patron", "WHERE LOWER(e.nombre) LIKE :patron" + filtro)
    r = _ejecutar(resumen, params)
    if not r["filas"]:
        return {"mensaje": f"No hay ninguna empresa cuyo nombre contenga '{nombre}'."}
    return {"resumen": r["filas"], "grupos": _ejecutar(grupos, params, limite=200)["filas"]}


def _registrar_gasto(concepto: str, categoria: str | None = None, fecha: str | None = None, total_reales: float | None = None, total_dolares: float | None = None, origen_usd: str | None = None, observaciones: str | None = None):
    from database import SessionLocal
    import models

    fecha_obj = None
    if fecha:
        try:
            fecha_obj = datetime.strptime(fecha.strip(), "%Y-%m-%d").date()
        except Exception:
            pass

    with SessionLocal() as db:
        gasto = models.GastoEmpresa(
            fecha=fecha_obj,
            concepto=concepto.strip().upper(),
            categoria=categoria.strip().upper() if categoria else None,
            total_reales=total_reales,
            total_dolares=total_dolares,
            origen_usd=origen_usd or "CLAUDE CHAT",
            observaciones=observaciones,
        )
        db.add(gasto)
        db.commit()
        db.refresh(gasto)
        return {
            "mensaje": "Gasto registrado exitosamente",
            "id": gasto.id,
            "fecha": str(gasto.fecha) if gasto.fecha else None,
            "concepto": gasto.concepto,
            "categoria": gasto.categoria,
            "total_reales": gasto.total_reales,
            "total_dolares": gasto.total_dolares,
            "origen_usd": gasto.origen_usd,
            "observaciones": gasto.observaciones,
        }


class RegistroAsistenciaInput(BaseModel):
    empresa: str = Field(..., description="Nombre de la empresa/agencia tal como figura en la planilla (ej: 'PANAM', 'WOLF').")
    estudiantes_reales: int = Field(0, description="Cantidad real de chicos/estudiantes que entraron.")
    padres_reales: int = Field(0, description="Cantidad real de padres que entraron.")
    staff_reales: int = Field(0, description="Cantidad real de staff/guías/coordinadores que entraron.")
    total_real: Optional[int] = Field(None, description="Total real si la planilla solo informa el total o difiere de la suma.")
    grupo: Optional[str] = Field(None, description="Nombre del grupo específico si la planilla lo discrimina por grupo.")
    observaciones: Optional[str] = Field(None, description="Observaciones de esa fila (ej: pulseras, menores, etc.).")


def _buscar_eventos_fecha(fecha: str | None = None, boliche: str | None = None, tipo: str | None = "DISCO"):
    from database import SessionLocal
    import models
    from routers.asistencias_reales import calcular_reservado_fecha_evento, _normalizar_texto

    fecha_obj = None
    if fecha:
        try:
            fecha_obj = datetime.strptime(fecha.strip(), "%Y-%m-%d").date()
        except Exception:
            return {"error": f"Formato de fecha inválido '{fecha}'. Usá YYYY-MM-DD."}

    boliche_norm = _normalizar_texto(boliche) if boliche else ""

    with SessionLocal() as db:
        q = db.query(models.FechaEvento).join(models.Evento)
        if tipo and tipo.strip().upper() != "TODOS":
            q = q.filter(models.Evento.tipo == tipo.strip().upper())
        if fecha_obj:
            q = q.filter(models.FechaEvento.fecha >= fecha_obj - timedelta(days=1))
            q = q.filter(models.FechaEvento.fecha <= fecha_obj + timedelta(days=1))

        fechas = q.order_by(models.FechaEvento.fecha.desc(), models.Evento.nombre.asc()).limit(60).all()

        resultados = []
        for fe in fechas:
            if not fe.evento:
                continue
            if boliche_norm:
                ev_norm = _normalizar_texto(fe.evento.nombre)
                comp_norm = _normalizar_texto(fe.evento.complejo)
                if boliche_norm not in ev_norm and boliche_norm not in comp_norm:
                    continue

            reservados = calcular_reservado_fecha_evento(fe)
            cant_reales = db.query(models.AsistenciaReal).filter(
                models.AsistenciaReal.fecha_evento_id == fe.id
            ).count()

            resultados.append({
                "fecha_evento_id": fe.id,
                "fecha": str(fe.fecha),
                "es_fecha_exacta": (fe.fecha == fecha_obj) if fecha_obj else True,
                "evento": fe.evento.nombre,
                "tipo": fe.evento.tipo,
                "complejo": fe.evento.complejo,
                "tematica": fe.tematica.nombre if fe.tematica else None,
                "con_alcohol": bool(fe.con_alcohol),
                "es_mix": bool(getattr(fe, "es_mix_evento", False)),
                "planilla_ya_cargada": cant_reales > 0,
                "registros_reales_actuales": cant_reales,
                "empresas_reservadas": [
                    {
                        "empresa_id": e["empresa_id"],
                        "empresa": e["empresa_nombre"],
                        "reservado_estudiantes": e["estudiantes"],
                        "reservado_padres": e["padres"],
                        "reservado_staff": e["staff"],
                        "reservado_total": e["total"],
                        "grupos": [g["grupo_nombre"] for g in e["grupos"]],
                    }
                    for e in sorted(reservados.values(), key=lambda x: x["empresa_nombre"].lower())
                ],
            })

        return {"total_encontrados": len(resultados), "eventos": resultados}


def _cargar_planilla_asistencia(
    fecha_evento_id: int,
    registros: list[dict],
    reemplazar_existentes: bool = False,
    firmado_por: str | None = None,
):
    from database import SessionLocal
    import models
    from routers.asistencias_reales import (
        resolver_empresa_y_grupo,
        _calcular_total_real,
        comparar_fecha_evento,
    )

    with SessionLocal() as db:
        fe = db.get(models.FechaEvento, fecha_evento_id)
        if not fe or not fe.evento:
            return {"error": f"No existe FechaEvento con id={fecha_evento_id}."}

        if reemplazar_existentes:
            db.query(models.AsistenciaReal).filter(
                models.AsistenciaReal.fecha_evento_id == fecha_evento_id
            ).delete(synchronize_session=False)
            db.flush()

        no_encontradas = []
        cargados = []
        now = datetime.utcnow()

        for item in registros:
            emp_txt = (item.get("empresa") or "").strip()
            grupo_txt = (item.get("grupo") or "").strip() or None
            est = max(0, int(item.get("estudiantes_reales") or 0))
            padres = max(0, int(item.get("padres_reales") or 0))
            staff = max(0, int(item.get("staff_reales") or 0))
            total_real = _calcular_total_real(est, padres, staff, item.get("total_real"))
            obs = item.get("observaciones")

            emp_obj, grupo_obj = resolver_empresa_y_grupo(emp_txt, fecha_evento_id, db, grupo_nombre=grupo_txt)
            if not emp_obj:
                no_encontradas.append(emp_txt)

            existente = None
            if not reemplazar_existentes and emp_obj:
                q = db.query(models.AsistenciaReal).filter(
                    models.AsistenciaReal.fecha_evento_id == fecha_evento_id,
                    models.AsistenciaReal.empresa_id == emp_obj.id,
                )
                if grupo_obj:
                    q = q.filter(models.AsistenciaReal.grupo_id == grupo_obj.id)
                else:
                    q = q.filter(models.AsistenciaReal.grupo_id.is_(None))
                existente = q.first()

            if existente:
                existente.empresa_nombre_raw = emp_txt or existente.empresa_nombre_raw
                existente.estudiantes_reales = est
                existente.padres_reales = padres
                existente.staff_reales = staff
                existente.total_real = total_real
                if firmado_por is not None:
                    existente.firmado_por = firmado_por
                if obs is not None:
                    existente.observaciones = obs
                existente.origen = "CLAUDE_MCP"
                existente.actualizado_en = now
                accion = "actualizado"
            else:
                nuevo = models.AsistenciaReal(
                    fecha_evento_id=fecha_evento_id,
                    empresa_id=emp_obj.id if emp_obj else None,
                    grupo_id=grupo_obj.id if grupo_obj else None,
                    empresa_nombre_raw=emp_txt,
                    estudiantes_reales=est,
                    padres_reales=padres,
                    staff_reales=staff,
                    total_real=total_real,
                    firmado_por=firmado_por,
                    observaciones=obs,
                    origen="CLAUDE_MCP",
                    cargado_en=now,
                    actualizado_en=now,
                )
                db.add(nuevo)
                accion = "creado"

            cargados.append({
                "empresa_leida": emp_txt,
                "empresa_vinculada": emp_obj.nombre if emp_obj else None,
                "grupo_vinculado": grupo_obj.nombre if grupo_obj else None,
                "total_real": total_real,
                "accion": accion,
            })

        db.commit()

        comparativa = comparar_fecha_evento(fecha_evento_id, db)
        return {
            "mensaje": f"Planilla cargada para {fe.evento.nombre} ({fe.fecha})",
            "fecha_evento_id": fecha_evento_id,
            "evento": fe.evento.nombre,
            "fecha": str(fe.fecha),
            "firmado_por": firmado_por,
            "registros_procesados": cargados,
            "empresas_no_vinculadas": no_encontradas,
            "comparativa_noche": comparativa,
        }


def _comparativa_asistencia(
    empresa: str | None = None,
    fecha_evento_id: int | None = None,
    fecha_desde: str | None = None,
    fecha_hasta: str | None = None,
    solo_discos: bool = False,
):
    from database import SessionLocal
    import models
    from routers.asistencias_reales import (
        comparar_fecha_evento,
        comparar_empresa,
        resolver_empresa_y_grupo,
    )

    with SessionLocal() as db:
        if fecha_evento_id:
            return comparar_fecha_evento(fecha_evento_id, db)

        if empresa:
            emp_obj, _ = resolver_empresa_y_grupo(empresa, None, db)
            if not emp_obj:
                return {"error": f"No se encontró ninguna empresa coincidente con '{empresa}'."}
            comp = comparar_empresa(emp_obj.id, db, solo_discos=solo_discos)
            if fecha_desde or fecha_hasta:
                noches_filtradas = [
                    n for n in comp["noches"]
                    if (not fecha_desde or n["fecha"] >= fecha_desde)
                    and (not fecha_hasta or n["fecha"] <= fecha_hasta)
                ]
                comp["noches"] = noches_filtradas
            return comp

        # Resumen general por noches en rango
        q = db.query(models.FechaEvento).join(models.Evento)
        if solo_discos:
            q = q.filter(models.Evento.tipo == "DISCO")
        if fecha_desde:
            q = q.filter(models.FechaEvento.fecha >= datetime.strptime(fecha_desde, "%Y-%m-%d").date())
        if fecha_hasta:
            q = q.filter(models.FechaEvento.fecha <= datetime.strptime(fecha_hasta, "%Y-%m-%d").date())
        fechas = q.order_by(models.FechaEvento.fecha.desc()).limit(30).all()

        return {
            "noches": [
                {
                    "fecha_evento_id": fe.id,
                    "fecha": str(fe.fecha),
                    "evento": fe.evento.nombre if fe.evento else "",
                    "tipo": fe.evento.tipo if fe.evento else "",
                    "comparativa": comparar_fecha_evento(fe.id, db)["totales"],
                }
                for fe in fechas
            ]
        }


_PERMITIDAS = ("select", "with", "table", "values", "explain")


def crear_conector():
    from mcp.server.fastmcp import FastMCP

    token = os.environ["MCP_TOKEN"].strip()
    mcp = FastMCP(
        "Eventos Camboriú",
        instructions=INSTRUCCIONES,
        host="0.0.0.0",  # desactiva el filtro de host local: el servicio corre detrás de Render
        stateless_http=True,
        json_response=True,
        streamable_http_path="/mcp",
    )

    @mcp.tool()
    async def resumen_empresa(nombre: str, anio: int | None = None) -> dict:
        """PAX totales (estudiantes + padres + guías), cantidad de grupos y detalle por grupo de una empresa.
        `nombre` puede ser parcial y no distingue mayúsculas (ej. 'panam').
        `anio` opcional filtra por el año de fecha_entrada de los grupos (temporada)."""
        return await anyio.to_thread.run_sync(_resumen_empresa, nombre, anio)

    @mcp.tool()
    async def registrar_gasto(
        concepto: str,
        categoria: str | None = None,
        fecha: str | None = None,
        total_reales: float | None = None,
        total_dolares: float | None = None,
        origen_usd: str | None = "CLAUDE CHAT",
        observaciones: str | None = None,
    ) -> dict:
        """Registra un nuevo gasto operativo en la base de datos de la empresa.
        - concepto: Por ejemplo 'OFICINA', 'GREENVALLEY', 'MUSIC PARK', 'OPERATIVO', etc.
        - categoria: Detalle del gasto, ej. 'ALQUILER', 'SUELDO BRIAN', 'INTERNET', 'CONTADOR', etc.
        - fecha: Formato 'YYYY-MM-DD' (opcional si aún no tiene fecha).
        - total_reales: Monto en reales (BRL) si aplica.
        - total_dolares: Monto en dólares (USD) si aplica.
        - origen_usd: 'PLANILLA', 'CALCULADO 5.1', etc. (por defecto 'CLAUDE CHAT').
        - observaciones: Notas adicionales (opcional)."""
        return await anyio.to_thread.run_sync(
            _registrar_gasto, concepto, categoria, fecha, total_reales, total_dolares, origen_usd, observaciones
        )

    @mcp.tool()
    async def buscar_eventos_fecha(
        fecha: str | None = None,
        boliche: str | None = None,
        tipo: str | None = "DISCO",
    ) -> dict:
        """Busca un evento/boliche y fecha en el calendario para obtener su `fecha_evento_id` y las empresas reservadas esa noche.
        Usalo ANTES de llamar a `cargar_planilla_asistencia` cuando el usuario suba una foto de una planilla nocturna.
        - fecha: Fecha en formato 'YYYY-MM-DD' (busca la fecha exacta y +/- 1 día por las dudas de cierre después de medianoche).
        - boliche: Nombre parcial del boliche o evento (ej: 'green', 'taj', 'shed').
        - tipo: Tipo de evento ('DISCO' por defecto, o 'TODOS')."""
        return await anyio.to_thread.run_sync(_buscar_eventos_fecha, fecha, boliche, tipo)

    @mcp.tool()
    async def cargar_planilla_asistencia(
        fecha_evento_id: int,
        registros: list[RegistroAsistenciaInput],
        reemplazar_existentes: bool = False,
        firmado_por: str | None = None,
    ) -> dict:
        """Carga en la base de datos la asistencia real leída de la foto de la planilla nocturna firmada de un boliche/evento.
        - fecha_evento_id: ID obtenido con `buscar_eventos_fecha`.
        - registros: Lista de filas por empresa (y opcionalmente grupo) con estudiantes_reales, padres_reales, staff_reales, total_real y observaciones.
        - reemplazar_existentes: Si es True borra registros previos de esa fecha_evento antes de cargar (por defecto False: actualiza por empresa).
        - firmado_por: Nombre(s) de los generales/coordinadores que firmaron la planilla."""
        payload = [r.model_dump() for r in registros]
        return await anyio.to_thread.run_sync(
            _cargar_planilla_asistencia, fecha_evento_id, payload, reemplazar_existentes, firmado_por
        )

    @mcp.tool()
    async def comparativa_asistencia(
        empresa: str | None = None,
        fecha_evento_id: int | None = None,
        fecha_desde: str | None = None,
        fecha_hasta: str | None = None,
        solo_discos: bool = False,
    ) -> dict:
        """Compara las 2 fuentes: la RESERVA de la empresa vs la ASISTENCIA REAL de la planilla firmada, para agilizar liquidaciones.
        - empresa: Nombre parcial de la empresa (ej: 'PANAM'). Devuelve todas sus noches con Reserva vs Real y diferencia.
        - fecha_evento_id: ID de una fecha de boliche puntual para ver la comparativa de esa noche.
        - fecha_desde / fecha_hasta: Filtro opcional 'YYYY-MM-DD'."""
        return await anyio.to_thread.run_sync(
            _comparativa_asistencia, empresa, fecha_evento_id, fecha_desde, fecha_hasta, solo_discos
        )

    @mcp.tool()
    async def esquema() -> dict:
        """Lista todas las tablas con sus columnas y relaciones."""
        return await anyio.to_thread.run_sync(_esquema)

    @mcp.tool()
    async def consultar_sql(consulta: str) -> dict:
        """Ejecuta una consulta SQL de SOLO LECTURA (SELECT / WITH) en PostgreSQL.
        Máximo 500 filas y 15 segundos. Para totales usá SUM/COUNT con GROUP BY.
        Para nombres usá ILIKE '%texto%'."""
        if not consulta.strip().lower().startswith(_PERMITIDAS):
            return {"error": "Solo se permiten consultas de lectura que empiecen con SELECT o WITH."}
        try:
            return await anyio.to_thread.run_sync(_ejecutar, consulta)
        except Exception as e:  # el error vuelve a Claude para que corrija la consulta
            mensaje = str(getattr(e, "orig", e)).strip()
            if "read-only transaction" in mensaje:
                mensaje = "La conexión es de solo lectura: no se pueden modificar datos."
            return {"error": mensaje}

    return token, mcp


def montar_conector(app):
    """Monta el conector en /<MCP_TOKEN>/mcp si MCP_TOKEN está configurada. Nunca rompe el backend."""
    token = os.getenv("MCP_TOKEN", "").strip()
    if not token:
        print("Conector de Claude: desactivado (falta MCP_TOKEN).")
        return
    if len(token) < 24:
        print("Conector de Claude: desactivado (MCP_TOKEN debe tener al menos 24 caracteres).")
        return
    try:
        token, mcp = crear_conector()
        app.mount(f"/{token}", mcp.streamable_http_app())
    except Exception as e:
        print(f"Conector de Claude: no se pudo iniciar ({e}). El backend sigue funcionando.")
        return

    # El conector necesita su administrador de sesiones activo mientras corre la app.
    lifespan_original = app.router.lifespan_context

    @contextlib.asynccontextmanager
    async def lifespan(a):
        async with mcp.session_manager.run():
            async with lifespan_original(a) as estado:
                yield estado

    app.router.lifespan_context = lifespan
    print("Conector de Claude: activo en /<MCP_TOKEN>/mcp")
