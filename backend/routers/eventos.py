from notifications_service import notify_role, format_fecha_humana, format_fecha_iso
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from database import get_db
import models, schemas

router = APIRouter(prefix="/eventos", tags=["Eventos"])


# =====================================
# LISTAR EVENTOS (para modal)
# =====================================
@router.get("/")
def listar_eventos(db: Session = Depends(get_db)):
    return db.query(models.Evento).all()


def _clean_opt(val: str | None) -> str | None:
    if val is None:
        return None
    cleaned = val.strip()
    return cleaned or None


# =====================================
# CREAR EVENTO BASE
# =====================================
@router.post("/")
def crear_evento(data: schemas.EventoCreate, db: Session = Depends(get_db)):
    payload = data.dict()
    payload["nombre"] = (payload.get("nombre") or "").strip()
    payload["complejo"] = _clean_opt(payload.get("complejo"))
    payload["ubicacion"] = _clean_opt(payload.get("ubicacion"))
    payload["maps_url"] = _clean_opt(payload.get("maps_url"))
    e = models.Evento(**payload)
    db.add(e)
    db.commit()
    db.refresh(e)
    return e


# =====================================
# CREAR FECHA EVENTO GLOBAL
# =====================================
@router.post("/fecha")
def crear_fecha_evento(data: schemas.FechaEventoCreate, db: Session = Depends(get_db)):
    payload = data.dict()
    if data.es_privado:
        if not data.empresa_privada_id:
            raise HTTPException(400, "Debes seleccionar una empresa para eventos privados")
        empresa = db.get(models.Empresa, data.empresa_privada_id)
        if not empresa:
            raise HTTPException(400, "Empresa no válida para evento privado")
    else:
        payload["empresa_privada_id"] = None
    f = models.FechaEvento(**payload)
    db.add(f)
    db.commit()
    db.refresh(f)
    try:
        evento_nom = f.evento.nombre if f.evento else "Evento"
        fecha_str = format_fecha_humana(f.fecha)
        fecha_iso = format_fecha_iso(f.fecha)

        detalles = []
        if f.horario:
            detalles.append(f"Horario: {f.horario}")
        if f.tematica:
            detalles.append(f"Temática: {f.tematica.nombre}")
        if getattr(f, "show", None):
            detalles.append(f"Show: {f.show}")
        if getattr(f, "animador", None):
            detalles.append(f"Animador/DJ: {f.animador}")
        if getattr(f, "cantidad_cajas", None) is not None:
            detalles.append(f"Cajas: {f.cantidad_cajas}")
        if getattr(f, "cantidad_seguridad", None) is not None:
            detalles.append(f"Seguridad: {f.cantidad_seguridad}")
        if getattr(f, "cantidad_limpieza", None) is not None:
            detalles.append(f"Limpieza: {f.cantidad_limpieza}")
        if getattr(f, "cantidad_ambulancias", None) is not None:
            detalles.append(f"Ambulancias: {f.cantidad_ambulancias}")
        if getattr(f, "es_mix_evento", False):
            detalles.append("Mix (pulsera)")
        elif f.con_alcohol:
            detalles.append("Con alcohol")

        detalle_str = f" ({', '.join(detalles)})" if detalles else ""

        notify_role(
            role=["equipo", "admin"],
            title=f"📅 Nueva fecha: {evento_nom} ({fecha_str})",
            body=f"Se agregó {evento_nom} para el día {fecha_str} al calendario{detalle_str}.",
            url=f"/calendario?fecha={fecha_iso}"
        )
    except Exception as e:
        print(f"Error notificando: {e}")
    return f


# =====================================
# ELIMINAR FECHA EVENTO (FIX 404)
# =====================================
@router.delete("/fecha/{fecha_evento_id}")
def eliminar_fecha_evento(fecha_evento_id: int, db: Session = Depends(get_db)):
    f = db.get(models.FechaEvento, fecha_evento_id)

    if not f:
        raise HTTPException(404)

    evento_nom = f.evento.nombre if f.evento else "Evento"
    fecha_str = format_fecha_humana(f.fecha)
    fecha_iso = format_fecha_iso(f.fecha)
    db.delete(f)
    db.commit()
    try:
        notify_role(
            role=["equipo", "admin"],
            title=f"❌ Fecha cancelada: {evento_nom} ({fecha_str})",
            body=f"Se dio de baja la fecha del {fecha_str} para {evento_nom}.",
            url=f"/calendario?fecha={fecha_iso}"
        )
    except Exception as e:
        print(f"Error notificando: {e}")

    return {"ok": True}

# =====================================
# EDITAR EVENTO (Definición)
# =====================================
@router.put("/{evento_id}")
def editar_evento(evento_id: int, data: schemas.EventoUpdate, db: Session = Depends(get_db)):
    e = db.get(models.Evento, evento_id)
    if not e:
        raise HTTPException(404, "Evento no encontrado")

    if data.nombre is not None:
        nombre_limpio = data.nombre.strip()
        if not nombre_limpio:
            raise HTTPException(400, "El nombre no puede estar vacío")
        e.nombre = nombre_limpio

    e.capacidad_maxima = data.capacidad_maxima
    e.complejo = _clean_opt(data.complejo)
    e.ubicacion = _clean_opt(data.ubicacion)
    e.maps_url = _clean_opt(data.maps_url)
    db.commit()
    db.refresh(e)
    return e

@router.delete("/{evento_id}")
def eliminar_evento(evento_id: int, db: Session = Depends(get_db)):
    e = db.get(models.Evento, evento_id)
    if not e:
        raise HTTPException(404, "Evento no encontrado")

    # PRECAUCIÓN: Esto fallará si hay fecha_evento (fechas) asociados
    # por la ForeignKey. Deberiamos borrar las fechas primero?
    # O permitimos que falle si tiene uso.
    # Dado que es una app pequeña, mejor borramos todo (Cascade manual).
    
    # 1. Borrar asignaciones de las fechas de este evento
    # (Muy costoso si hay miles, pero ok por ahora)
    # Join con FechaEvento
    # db.query(models.Asignacion).join(models.FechaEvento).filter(models.FechaEvento.evento_id == evento_id).delete()
    
    # Simpler: Borrar Fechas (y dejar que SQLAlchemy cascade si está configurado, o hacerlo manual)
    # models.py no tiene cascade="all, delete", asi que manual.
    fechas = db.query(models.FechaEvento).filter_by(evento_id=evento_id).all()
    for f in fechas:
        asignaciones_ids = [a.id for a in db.query(models.Asignacion.id).filter_by(fecha_evento_id=f.id).all()]
        if asignaciones_ids:
            db.query(models.Voucher).filter(models.Voucher.asignacion_id.in_(asignaciones_ids)).delete(synchronize_session=False)
            db.query(models.Asignacion).filter(models.Asignacion.id.in_(asignaciones_ids)).delete(synchronize_session=False)
        db.delete(f)

    db.delete(e)
    db.commit()

    return {"ok": True}
