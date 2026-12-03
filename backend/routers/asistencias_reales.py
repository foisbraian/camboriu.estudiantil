from datetime import date, datetime
from collections import defaultdict
from typing import Optional
import io
import tempfile
import unicodedata

from fastapi import APIRouter, Depends, HTTPException, Query, BackgroundTasks
from fastapi.responses import FileResponse
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from openpyxl.utils import get_column_letter
from sqlalchemy.orm import Session

from database import get_db
import models
import schemas

router = APIRouter(prefix="/asistencias-reales", tags=["Asistencias Reales"])


def _normalizar_texto(texto: str | None) -> str:
    if not texto:
        return ""
    sin_acentos = "".join(
        c for c in unicodedata.normalize("NFKD", texto)
        if not unicodedata.combining(c)
    )
    return " ".join(sin_acentos.strip().lower().split())


def _calcular_total_real(est: int, padres: int, staff: int, total_explicito: Optional[int]) -> int:
    suma = max(0, int(est or 0)) + max(0, int(padres or 0)) + max(0, int(staff or 0))
    if total_explicito is not None and total_explicito >= 0:
        if suma == 0 or total_explicito > 0:
            return int(total_explicito)
    return suma


def _cleanup_file(path: str):
    import os
    try:
        os.remove(path)
    except OSError:
        pass


def resolver_empresa_y_grupo(
    empresa_nombre: str,
    fecha_evento_id: Optional[int],
    db: Session,
    grupo_nombre: Optional[str] = None,
) -> tuple[Optional[models.Empresa], Optional[models.Grupo]]:
    """Resuelve una empresa por nombre (exacto o parcial), priorizando las reservadas en ese fecha_evento."""
    objetivo = _normalizar_texto(empresa_nombre)
    if not objetivo:
        return None, None

    empresas = db.query(models.Empresa).all()
    reservadas_ids: set[int] = set()
    if fecha_evento_id:
        asigs = (
            db.query(models.Asignacion)
            .join(models.Grupo)
            .filter(models.Asignacion.fecha_evento_id == fecha_evento_id)
            .all()
        )
        reservadas_ids = {a.grupo.empresa_id for a in asigs if a.grupo and a.grupo.empresa_id}

    emp_match: Optional[models.Empresa] = None

    # 1. Exacto dentro de reservadas
    for e in empresas:
        if e.id in reservadas_ids and _normalizar_texto(e.nombre) == objetivo:
            emp_match = e
            break
    # 2. Exacto global
    if not emp_match:
        for e in empresas:
            if _normalizar_texto(e.nombre) == objetivo:
                emp_match = e
                break
    # 3. Parcial dentro de reservadas
    if not emp_match and reservadas_ids:
        candidatos = [
            e for e in empresas
            if e.id in reservadas_ids
            and (objetivo in _normalizar_texto(e.nombre) or _normalizar_texto(e.nombre) in objetivo)
        ]
        if len(candidatos) == 1:
            emp_match = candidatos[0]
        elif len(candidatos) > 1:
            emp_match = max(candidatos, key=lambda x: len(_normalizar_texto(x.nombre)))
    # 4. Parcial global
    if not emp_match:
        candidatos = [
            e for e in empresas
            if objetivo in _normalizar_texto(e.nombre) or _normalizar_texto(e.nombre) in objetivo
        ]
        if len(candidatos) == 1:
            emp_match = candidatos[0]
        elif len(candidatos) > 1:
            emp_match = max(candidatos, key=lambda x: len(_normalizar_texto(x.nombre)))

    grupo_match: Optional[models.Grupo] = None
    if emp_match and grupo_nombre:
        g_obj = _normalizar_texto(grupo_nombre)
        if g_obj:
            for g in emp_match.grupos:
                if _normalizar_texto(g.nombre) == g_obj:
                    grupo_match = g
                    break
            if not grupo_match:
                for g in emp_match.grupos:
                    gn = _normalizar_texto(g.nombre)
                    if g_obj in gn or gn in g_obj:
                        grupo_match = g
                        break

    return emp_match, grupo_match


def calcular_reservado_fecha_evento(fecha_evento: models.FechaEvento) -> dict[int, dict]:
    """Agrupa las reservas válidas de un FechaEvento por empresa_id."""
    from .calendario import asignacion_valida_en_fecha
    from .vouchers import obtener_desglose_asignacion

    por_empresa: dict[int, dict] = {}
    vistos: set[tuple[int, bool]] = set()

    for asig in fecha_evento.asignaciones:
        grupo = asig.grupo
        if not grupo or not grupo.empresa:
            continue
        if not asignacion_valida_en_fecha(asig, fecha_evento.fecha, fecha_evento.evento):
            continue

        es_opc = bool(getattr(asig, "es_opcional", False))
        key = (grupo.id, es_opc)
        if key in vistos:
            continue
        vistos.add(key)

        est, padres, staff = obtener_desglose_asignacion(asig)
        total = est + padres + staff
        emp = grupo.empresa

        if emp.id not in por_empresa:
            por_empresa[emp.id] = {
                "empresa_id": emp.id,
                "empresa_nombre": emp.nombre,
                "estudiantes": 0,
                "padres": 0,
                "staff": 0,
                "total": 0,
                "grupos": [],
            }

        entry = por_empresa[emp.id]
        entry["estudiantes"] += est
        entry["padres"] += padres
        entry["staff"] += staff
        entry["total"] += total
        entry["grupos"].append({
            "grupo_id": grupo.id,
            "grupo_nombre": grupo.nombre,
            "estudiantes": est,
            "padres": padres,
            "staff": staff,
            "total": total,
            "es_opcional": es_opc,
        })

    for entry in por_empresa.values():
        entry["grupos"].sort(key=lambda g: (g["grupo_nombre"] or "").lower())

    return por_empresa


def comparar_fecha_evento(fecha_evento_id: int, db: Session) -> dict:
    """Devuelve la comparativa completa Reserva vs Planilla Real para un FechaEvento."""
    fe = db.get(models.FechaEvento, fecha_evento_id)
    if not fe:
        raise HTTPException(404, "Fecha de evento no encontrada")

    reservados = calcular_reservado_fecha_evento(fe)
    reales_rows = (
        db.query(models.AsistenciaReal)
        .filter(models.AsistenciaReal.fecha_evento_id == fecha_evento_id)
        .order_by(models.AsistenciaReal.id.asc())
        .all()
    )

    reales_por_key: dict[str, dict] = {}
    for row in reales_rows:
        if row.empresa_id:
            key = f"emp:{row.empresa_id}"
            emp_nombre = row.empresa.nombre if row.empresa else (row.empresa_nombre_raw or f"Empresa #{row.empresa_id}")
        else:
            raw_norm = (row.empresa_nombre_raw or "Sin empresa").strip()
            key = f"raw:{raw_norm.lower()}"
            emp_nombre = raw_norm

        if key not in reales_por_key:
            reales_por_key[key] = {
                "empresa_id": row.empresa_id,
                "empresa_nombre": emp_nombre,
                "estudiantes": 0,
                "padres": 0,
                "staff": 0,
                "total": 0,
                "registros": [],
            }

        bucket = reales_por_key[key]
        bucket["estudiantes"] += row.estudiantes_reales or 0
        bucket["padres"] += row.padres_reales or 0
        bucket["staff"] += row.staff_reales or 0
        bucket["total"] += row.total_real or 0
        bucket["registros"].append({
            "id": row.id,
            "fecha_evento_id": row.fecha_evento_id,
            "empresa_id": row.empresa_id,
            "empresa_nombre_raw": row.empresa_nombre_raw,
            "grupo_id": row.grupo_id,
            "grupo_nombre": row.grupo.nombre if row.grupo else None,
            "estudiantes_reales": row.estudiantes_reales or 0,
            "padres_reales": row.padres_reales or 0,
            "staff_reales": row.staff_reales or 0,
            "total_real": row.total_real or 0,
            "firmado_por": row.firmado_por,
            "observaciones": row.observaciones,
            "origen": row.origen,
            "cargado_en": row.cargado_en.isoformat() if row.cargado_en else None,
            "actualizado_en": row.actualizado_en.isoformat() if row.actualizado_en else None,
        })

    todas_keys = set(f"emp:{eid}" for eid in reservados.keys()) | set(reales_por_key.keys())
    empresas_comparativa = []

    for key in todas_keys:
        res_data = None
        if key.startswith("emp:"):
            eid = int(key.split(":", 1)[1])
            res_data = reservados.get(eid)
        real_data = reales_por_key.get(key)

        empresa_id = (res_data["empresa_id"] if res_data else None) or (real_data["empresa_id"] if real_data else None)
        empresa_nombre = (res_data["empresa_nombre"] if res_data else None) or (real_data["empresa_nombre"] if real_data else "")

        r_est = res_data["estudiantes"] if res_data else 0
        r_pdr = res_data["padres"] if res_data else 0
        r_stf = res_data["staff"] if res_data else 0
        r_tot = res_data["total"] if res_data else 0

        a_est = real_data["estudiantes"] if real_data else 0
        a_pdr = real_data["padres"] if real_data else 0
        a_stf = real_data["staff"] if real_data else 0
        a_tot = real_data["total"] if real_data else 0
        tiene_planilla = real_data is not None

        empresas_comparativa.append({
            "key": key,
            "empresa_id": empresa_id,
            "empresa_nombre": empresa_nombre,
            "reservado": {
                "estudiantes": r_est,
                "padres": r_pdr,
                "staff": r_stf,
                "total": r_tot,
                "grupos": res_data["grupos"] if res_data else [],
            },
            "real": {
                "cargado": tiene_planilla,
                "estudiantes": a_est,
                "padres": a_pdr,
                "staff": a_stf,
                "total": a_tot,
                "registros": real_data["registros"] if real_data else [],
            },
            "diferencia": {
                "estudiantes": (a_est - r_est) if tiene_planilla else None,
                "padres": (a_pdr - r_pdr) if tiene_planilla else None,
                "staff": (a_stf - r_stf) if tiene_planilla else None,
                "total": (a_tot - r_tot) if tiene_planilla else None,
            },
        })

    empresas_comparativa.sort(key=lambda x: (x["empresa_nombre"] or "").lower())

    tot_res_est = sum(e["reservado"]["estudiantes"] for e in empresas_comparativa)
    tot_res_pdr = sum(e["reservado"]["padres"] for e in empresas_comparativa)
    tot_res_stf = sum(e["reservado"]["staff"] for e in empresas_comparativa)
    tot_res = sum(e["reservado"]["total"] for e in empresas_comparativa)

    tot_real_est = sum(e["real"]["estudiantes"] for e in empresas_comparativa)
    tot_real_pdr = sum(e["real"]["padres"] for e in empresas_comparativa)
    tot_real_stf = sum(e["real"]["staff"] for e in empresas_comparativa)
    tot_real = sum(e["real"]["total"] for e in empresas_comparativa)

    return {
        "fecha_evento_id": fe.id,
        "fecha": str(fe.fecha),
        "evento_id": fe.evento_id,
        "evento_nombre": fe.evento.nombre if fe.evento else "",
        "evento_tipo": fe.evento.tipo if fe.evento else "",
        "complejo": fe.evento.complejo if fe.evento else None,
        "tematica": fe.tematica.nombre if fe.tematica else None,
        "con_alcohol": bool(fe.con_alcohol),
        "es_mix_evento": bool(getattr(fe, "es_mix_evento", False)),
        "planilla_cargada": len(reales_rows) > 0,
        "totales": {
            "reservado": {
                "estudiantes": tot_res_est,
                "padres": tot_res_pdr,
                "staff": tot_res_stf,
                "total": tot_res,
            },
            "real": {
                "estudiantes": tot_real_est,
                "padres": tot_real_pdr,
                "staff": tot_real_stf,
                "total": tot_real,
            },
            "diferencia": {
                "estudiantes": (tot_real_est - tot_res_est) if reales_rows else None,
                "padres": (tot_real_pdr - tot_res_pdr) if reales_rows else None,
                "staff": (tot_real_stf - tot_res_stf) if reales_rows else None,
                "total": (tot_real - tot_res) if reales_rows else None,
            },
        },
        "empresas": empresas_comparativa,
    }


def comparar_empresa(empresa_id: int, db: Session, solo_discos: bool = False) -> dict:
    """Devuelve comparativa noche por noche (Reserva vs Planilla Real) para una empresa."""
    empresa = db.get(models.Empresa, empresa_id)
    if not empresa:
        raise HTTPException(404, "Empresa no encontrada")

    from .calendario import asignacion_valida_en_fecha
    from .vouchers import obtener_desglose_asignacion

    por_fe: dict[int, dict] = {}

    def ensure_fe_bucket(fe: models.FechaEvento):
        if fe.id not in por_fe:
            por_fe[fe.id] = {
                "fecha_evento_id": fe.id,
                "fecha": str(fe.fecha),
                "evento_id": fe.evento_id,
                "evento_nombre": fe.evento.nombre if fe.evento else "",
                "evento_tipo": fe.evento.tipo if fe.evento else "",
                "tematica": fe.tematica.nombre if fe.tematica else None,
                "con_alcohol": bool(fe.con_alcohol),
                "es_mix_evento": bool(getattr(fe, "es_mix_evento", False)),
                "reservado": {"estudiantes": 0, "padres": 0, "staff": 0, "total": 0, "grupos": []},
                "real": {"cargado": False, "estudiantes": 0, "padres": 0, "staff": 0, "total": 0, "registros": []},
            }
        return por_fe[fe.id]

    vistos: set[tuple[int, int, bool]] = set()
    for g in empresa.grupos:
        for asig in g.asignaciones:
            fe = asig.fecha_evento
            if not fe or not fe.evento:
                continue
            if solo_discos and (fe.evento.tipo or "").upper() != "DISCO":
                continue
            if not asignacion_valida_en_fecha(asig, fe.fecha, fe.evento):
                continue

            es_opc = bool(getattr(asig, "es_opcional", False))
            key = (fe.id, g.id, es_opc)
            if key in vistos:
                continue
            vistos.add(key)

            est, padres, staff = obtener_desglose_asignacion(asig)
            total = est + padres + staff
            b = ensure_fe_bucket(fe)
            b["reservado"]["estudiantes"] += est
            b["reservado"]["padres"] += padres
            b["reservado"]["staff"] += staff
            b["reservado"]["total"] += total
            b["reservado"]["grupos"].append({
                "grupo_id": g.id,
                "grupo_nombre": g.nombre,
                "estudiantes": est,
                "padres": padres,
                "staff": staff,
                "total": total,
                "es_opcional": es_opc,
            })

    reales = (
        db.query(models.AsistenciaReal)
        .filter(models.AsistenciaReal.empresa_id == empresa_id)
        .all()
    )
    for row in reales:
        fe = row.fecha_evento
        if not fe or not fe.evento:
            continue
        if solo_discos and (fe.evento.tipo or "").upper() != "DISCO":
            continue
        b = ensure_fe_bucket(fe)
        b["real"]["cargado"] = True
        b["real"]["estudiantes"] += row.estudiantes_reales or 0
        b["real"]["padres"] += row.padres_reales or 0
        b["real"]["staff"] += row.staff_reales or 0
        b["real"]["total"] += row.total_real or 0
        b["real"]["registros"].append({
            "id": row.id,
            "grupo_id": row.grupo_id,
            "grupo_nombre": row.grupo.nombre if row.grupo else None,
            "estudiantes_reales": row.estudiantes_reales or 0,
            "padres_reales": row.padres_reales or 0,
            "staff_reales": row.staff_reales or 0,
            "total_real": row.total_real or 0,
            "firmado_por": row.firmado_por,
            "observaciones": row.observaciones,
            "origen": row.origen,
            "actualizado_en": row.actualizado_en.isoformat() if row.actualizado_en else None,
        })

    noches = list(por_fe.values())
    noches.sort(key=lambda x: (x["fecha"], x["evento_nombre"]))

    for n in noches:
        n["reservado"]["grupos"].sort(key=lambda g: (g["grupo_nombre"] or "").lower())
        if n["real"]["cargado"]:
            n["diferencia"] = {
                "estudiantes": n["real"]["estudiantes"] - n["reservado"]["estudiantes"],
                "padres": n["real"]["padres"] - n["reservado"]["padres"],
                "staff": n["real"]["staff"] - n["reservado"]["staff"],
                "total": n["real"]["total"] - n["reservado"]["total"],
            }
            firmas = list(dict.fromkeys(r["firmado_por"] for r in n["real"]["registros"] if r["firmado_por"]))
            obs = list(dict.fromkeys(r["observaciones"] for r in n["real"]["registros"] if r["observaciones"]))
            n["real"]["firmado_por"] = " · ".join(firmas) if firmas else None
            n["real"]["observaciones"] = " · ".join(obs) if obs else None
        else:
            n["diferencia"] = None
            n["real"]["firmado_por"] = None
            n["real"]["observaciones"] = None

    noches_con_planilla = [n for n in noches if n["real"]["cargado"]]
    tot_res_all = sum(n["reservado"]["total"] for n in noches)
    tot_res_est_all = sum(n["reservado"]["estudiantes"] for n in noches)
    tot_res_pdr_all = sum(n["reservado"]["padres"] for n in noches)
    tot_res_stf_all = sum(n["reservado"]["staff"] for n in noches)

    tot_res_comparables = sum(n["reservado"]["total"] for n in noches_con_planilla)
    tot_real_all = sum(n["real"]["total"] for n in noches_con_planilla)
    tot_real_est = sum(n["real"]["estudiantes"] for n in noches_con_planilla)
    tot_real_pdr = sum(n["real"]["padres"] for n in noches_con_planilla)
    tot_real_stf = sum(n["real"]["staff"] for n in noches_con_planilla)

    return {
        "empresa_id": empresa.id,
        "empresa_nombre": empresa.nombre,
        "noches": noches,
        "resumen": {
            "total_noches": len(noches),
            "noches_con_planilla": len(noches_con_planilla),
            "reservado_total": tot_res_all,
            "reservado_estudiantes": tot_res_est_all,
            "reservado_padres": tot_res_pdr_all,
            "reservado_staff": tot_res_stf_all,
            "reservado_noches_con_planilla": tot_res_comparables,
            "real_total": tot_real_all,
            "real_estudiantes": tot_real_est,
            "real_padres": tot_real_pdr,
            "real_staff": tot_real_stf,
            "diferencia_noches_cargadas": tot_real_all - tot_res_comparables,
        },
    }


@router.get("/noches")
def listar_noches(
    desde: Optional[date] = Query(None),
    hasta: Optional[date] = Query(None),
    tipo: Optional[str] = Query("DISCO"),
    evento_id: Optional[int] = Query(None),
    db: Session = Depends(get_db),
):
    """Lista fechas de evento con resumen de reservado vs planilla real cargada."""
    q = db.query(models.FechaEvento).join(models.Evento)
    if tipo and tipo.upper() != "TODOS":
        q = q.filter(models.Evento.tipo == tipo.upper())
    if evento_id:
        q = q.filter(models.FechaEvento.evento_id == evento_id)
    if desde:
        q = q.filter(models.FechaEvento.fecha >= desde)
    if hasta:
        q = q.filter(models.FechaEvento.fecha <= hasta)

    fechas = q.order_by(models.FechaEvento.fecha.desc(), models.Evento.nombre.asc()).all()

    resultados = []
    for fe in fechas:
        reservados = calcular_reservado_fecha_evento(fe)
        reales = (
            db.query(models.AsistenciaReal)
            .filter(models.AsistenciaReal.fecha_evento_id == fe.id)
            .all()
        )
        if not reservados and not reales:
            continue

        res_total = sum(v["total"] for v in reservados.values())
        res_est = sum(v["estudiantes"] for v in reservados.values())
        res_pdr = sum(v["padres"] for v in reservados.values())
        res_stf = sum(v["staff"] for v in reservados.values())

        real_total = sum(r.total_real or 0 for r in reales)
        real_est = sum(r.estudiantes_reales or 0 for r in reales)
        real_pdr = sum(r.padres_reales or 0 for r in reales)
        real_stf = sum(r.staff_reales or 0 for r in reales)

        firmas = list(dict.fromkeys(r.firmado_por for r in reales if r.firmado_por))

        resultados.append({
            "fecha_evento_id": fe.id,
            "fecha": str(fe.fecha),
            "evento_id": fe.evento_id,
            "evento_nombre": fe.evento.nombre if fe.evento else "",
            "evento_tipo": fe.evento.tipo if fe.evento else "",
            "tematica": fe.tematica.nombre if fe.tematica else None,
            "con_alcohol": bool(fe.con_alcohol),
            "es_mix_evento": bool(getattr(fe, "es_mix_evento", False)),
            "planilla_cargada": len(reales) > 0,
            "empresas_reservadas": len(reservados),
            "registros_cargados": len(reales),
            "firmado_por": " · ".join(firmas) if firmas else None,
            "reservado": {
                "estudiantes": res_est,
                "padres": res_pdr,
                "staff": res_stf,
                "total": res_total,
            },
            "real": {
                "estudiantes": real_est,
                "padres": real_pdr,
                "staff": real_stf,
                "total": real_total,
            },
            "diferencia": (real_total - res_total) if reales else None,
        })

    return resultados


@router.get("/fecha/{fecha_evento_id}")
def obtener_comparativa_fecha(fecha_evento_id: int, db: Session = Depends(get_db)):
    return comparar_fecha_evento(fecha_evento_id, db)


@router.get("/empresa/{empresa_id}")
def obtener_comparativa_empresa(
    empresa_id: int,
    solo_discos: bool = Query(False),
    db: Session = Depends(get_db),
):
    return comparar_empresa(empresa_id, db, solo_discos=solo_discos)


@router.get("/empresa/{empresa_id}/excel")
def exportar_comparativa_empresa_excel(
    empresa_id: int,
    background_tasks: BackgroundTasks,
    solo_discos: bool = Query(True),
    db: Session = Depends(get_db),
):
    data = comparar_empresa(empresa_id, db, solo_discos=solo_discos)

    wb = Workbook()
    ws = wb.active
    ws.title = "Reserva vs Real"

    font_title = Font(name="Calibri", size=14, bold=True, color="0F172A")
    font_sub = Font(name="Calibri", size=10, italic=True, color="475569")
    font_header = Font(name="Calibri", size=10, bold=True, color="FFFFFF")
    font_data = Font(name="Calibri", size=10, color="0F172A")
    font_bold = Font(name="Calibri", size=10, bold=True, color="0F172A")

    fill_header = PatternFill(start_color="0F172A", end_color="0F172A", fill_type="solid")
    fill_total = PatternFill(start_color="E2E8F0", end_color="E2E8F0", fill_type="solid")
    thin = Side(border_style="thin", color="CBD5E1")
    border = Border(left=thin, right=thin, top=thin, bottom=thin)

    ws["A1"] = f"COMPARATIVA RESERVA VS PLANILLA REAL — {data['empresa_nombre']}"
    ws["A1"].font = font_title
    res = data["resumen"]
    ws["A2"] = (
        f"Noches con planilla: {res['noches_con_planilla']}/{res['total_noches']}  |  "
        f"Reservado (noches cargadas): {res['reservado_noches_con_planilla']}  |  "
        f"Real: {res['real_total']}  |  Diferencia: {res['diferencia_noches_cargadas']}"
    )
    ws["A2"].font = font_sub

    headers = [
        "Fecha", "Boliche / Evento", "Temática", "Grupos Reservados",
        "Res. Chicos", "Res. Padres", "Res. Staff", "Res. Total",
        "Real Chicos", "Real Padres", "Real Staff", "Real Total",
        "Diferencia", "Firmado por", "Observaciones"
    ]
    row_idx = 4
    for col_idx, h in enumerate(headers, start=1):
        c = ws.cell(row=row_idx, column=col_idx, value=h)
        c.font = font_header
        c.fill = fill_header
        c.alignment = Alignment(horizontal="center", vertical="center")
        c.border = border

    for n in data["noches"]:
        row_idx += 1
        grupos_txt = ", ".join(g["grupo_nombre"] for g in n["reservado"]["grupos"]) or "-"
        r_vals = [
            n["fecha"],
            n["evento_nombre"],
            n["tematica"] or "",
            grupos_txt,
            n["reservado"]["estudiantes"],
            n["reservado"]["padres"],
            n["reservado"]["staff"],
            n["reservado"]["total"],
            n["real"]["estudiantes"] if n["real"]["cargado"] else "",
            n["real"]["padres"] if n["real"]["cargado"] else "",
            n["real"]["staff"] if n["real"]["cargado"] else "",
            n["real"]["total"] if n["real"]["cargado"] else "",
            n["diferencia"]["total"] if n["diferencia"] is not None else "Pendiente",
            n["real"].get("firmado_por") or "",
            n["real"].get("observaciones") or "",
        ]
        for col_idx, val in enumerate(r_vals, start=1):
            c = ws.cell(row=row_idx, column=col_idx, value=val)
            c.font = font_bold if col_idx in (8, 12, 13) else font_data
            c.border = border

    row_idx += 1
    ws.cell(row=row_idx, column=1, value="TOTALES").font = font_bold
    ws.cell(row=row_idx, column=8, value=res["reservado_total"]).font = font_bold
    ws.cell(row=row_idx, column=12, value=res["real_total"]).font = font_bold
    ws.cell(row=row_idx, column=13, value=res["diferencia_noches_cargadas"]).font = font_bold
    for col_idx in range(1, len(headers) + 1):
        c = ws.cell(row=row_idx, column=col_idx)
        c.fill = fill_total
        c.border = border

    for col in ws.columns:
        col_letter = get_column_letter(col[0].column)
        max_len = max((len(str(cell.value or "")) for cell in col if cell.row >= 4), default=10)
        ws.column_dimensions[col_letter].width = max(min(max_len + 3, 42), 11)

    slug = "".join(c for c in data["empresa_nombre"] if c.isalnum() or c in ("-", "_")) or "Empresa"
    filename = f"Comparativa_Real_{slug}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.xlsx"
    with tempfile.NamedTemporaryFile(delete=False, suffix=".xlsx") as tmp:
        filepath = tmp.name
    wb.save(filepath)
    background_tasks.add_task(_cleanup_file, filepath)

    return FileResponse(
        filepath,
        filename=filename,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )


@router.post("/")
def crear_o_actualizar_asistencia(data: schemas.AsistenciaRealCreate, db: Session = Depends(get_db)):
    fe = db.get(models.FechaEvento, data.fecha_evento_id)
    if not fe:
        raise HTTPException(404, "Fecha de evento no encontrada")

    empresa_id = data.empresa_id
    empresa_raw = data.empresa_nombre_raw
    if empresa_id:
        emp = db.get(models.Empresa, empresa_id)
        if not emp:
            raise HTTPException(404, "Empresa no encontrada")
        if not empresa_raw:
            empresa_raw = emp.nombre
    elif empresa_raw:
        emp_res, _ = resolver_empresa_y_grupo(empresa_raw, data.fecha_evento_id, db)
        if emp_res:
            empresa_id = emp_res.id

    total_calc = _calcular_total_real(
        data.estudiantes_reales,
        data.padres_reales,
        data.staff_reales,
        data.total_real,
    )

    existente = None
    if empresa_id is not None:
        q = db.query(models.AsistenciaReal).filter(
            models.AsistenciaReal.fecha_evento_id == data.fecha_evento_id,
            models.AsistenciaReal.empresa_id == empresa_id,
        )
        if data.grupo_id is not None:
            q = q.filter(models.AsistenciaReal.grupo_id == data.grupo_id)
        else:
            q = q.filter(models.AsistenciaReal.grupo_id.is_(None))
        existente = q.first()

    now = datetime.utcnow()
    if existente:
        existente.estudiantes_reales = max(0, int(data.estudiantes_reales or 0))
        existente.padres_reales = max(0, int(data.padres_reales or 0))
        existente.staff_reales = max(0, int(data.staff_reales or 0))
        existente.total_real = total_calc
        existente.firmado_por = data.firmado_por
        existente.observaciones = data.observaciones
        existente.origen = data.origen or existente.origen
        existente.actualizado_en = now
        db.commit()
        db.refresh(existente)
        return {"ok": True, "id": existente.id, "actualizado": True}

    nuevo = models.AsistenciaReal(
        fecha_evento_id=data.fecha_evento_id,
        empresa_id=empresa_id,
        grupo_id=data.grupo_id,
        empresa_nombre_raw=empresa_raw,
        estudiantes_reales=max(0, int(data.estudiantes_reales or 0)),
        padres_reales=max(0, int(data.padres_reales or 0)),
        staff_reales=max(0, int(data.staff_reales or 0)),
        total_real=total_calc,
        firmado_por=data.firmado_por,
        observaciones=data.observaciones,
        origen=data.origen or "MANUAL",
        cargado_en=now,
        actualizado_en=now,
    )
    db.add(nuevo)
    db.commit()
    db.refresh(nuevo)
    return {"ok": True, "id": nuevo.id, "actualizado": False}


@router.put("/{registro_id}")
def actualizar_asistencia(registro_id: int, data: schemas.AsistenciaRealUpdate, db: Session = Depends(get_db)):
    reg = db.get(models.AsistenciaReal, registro_id)
    if not reg:
        raise HTTPException(404, "Registro no encontrado")

    if data.empresa_id is not None:
        reg.empresa_id = data.empresa_id
    if data.grupo_id is not None:
        reg.grupo_id = data.grupo_id
    if data.empresa_nombre_raw is not None:
        reg.empresa_nombre_raw = data.empresa_nombre_raw
    if data.estudiantes_reales is not None:
        reg.estudiantes_reales = max(0, int(data.estudiantes_reales))
    if data.padres_reales is not None:
        reg.padres_reales = max(0, int(data.padres_reales))
    if data.staff_reales is not None:
        reg.staff_reales = max(0, int(data.staff_reales))
    if data.firmado_por is not None:
        reg.firmado_por = data.firmado_por
    if data.observaciones is not None:
        reg.observaciones = data.observaciones

    reg.total_real = _calcular_total_real(
        reg.estudiantes_reales or 0,
        reg.padres_reales or 0,
        reg.staff_reales or 0,
        data.total_real,
    )
    reg.actualizado_en = datetime.utcnow()
    db.commit()
    db.refresh(reg)
    return {"ok": True, "id": reg.id}


@router.delete("/{registro_id}")
def eliminar_asistencia(registro_id: int, db: Session = Depends(get_db)):
    reg = db.get(models.AsistenciaReal, registro_id)
    if not reg:
        raise HTTPException(404, "Registro no encontrado")
    db.delete(reg)
    db.commit()
    return {"ok": True}
