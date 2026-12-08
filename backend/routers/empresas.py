from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session
from sqlalchemy import func

from database import get_db
import models
import schemas

router = APIRouter(prefix="/empresas", tags=["Empresas"])


# =====================================================
# CREAR EMPRESA
# =====================================================

@router.post("/", response_model=schemas.EmpresaOut)
def crear_empresa(data: schemas.EmpresaCreate, db: Session = Depends(get_db)):

    nombre_normalizado = data.nombre.strip().upper()

    existe = (
        db.query(models.Empresa)
        .filter(func.lower(models.Empresa.nombre) == nombre_normalizado.lower())
        .first()
    )

    if existe:
        raise HTTPException(
            status_code=400,
            detail="Ya existe una empresa con ese nombre"
        )

    empresa = models.Empresa(
        nombre=nombre_normalizado,
        numero_contacto=data.numero_contacto, anios_informados=data.anios_informados or ''
    )

    db.add(empresa)
    db.commit()
    db.refresh(empresa)

    return empresa


# =====================================================
# LISTAR EMPRESAS (con buscador)
# /empresas?search=pan
# =====================================================

@router.get("/", response_model=list[schemas.EmpresaOut])
def listar_empresas(
    search: str | None = Query(None),
    db: Session = Depends(get_db)
):

    query = db.query(models.Empresa)

    if search:
        query = query.filter(
            func.lower(models.Empresa.nombre).contains(search.lower())
        )

    empresas = query.order_by(models.Empresa.nombre.asc()).all()

    faltantes = [e for e in empresas if not e.codigo_acceso]
    if faltantes:
        for e in faltantes:
            e.codigo_acceso = models.generar_codigo()
        db.commit()

    return empresas


# =====================================================
# OBTENER 1 EMPRESA
# =====================================================

@router.get("/{empresa_id}", response_model=schemas.EmpresaOut)
def obtener_empresa(empresa_id: int, db: Session = Depends(get_db)):

    empresa = db.get(models.Empresa, empresa_id)

    if not empresa:
        raise HTTPException(404, "Empresa no encontrada")

    if not empresa.codigo_acceso:
        empresa.codigo_acceso = models.generar_codigo()
        db.commit()
        db.refresh(empresa)

    return empresa


# =====================================================
# EDITAR EMPRESA
# =====================================================

@router.put("/{empresa_id}", response_model=schemas.EmpresaOut)
def editar_empresa(
    empresa_id: int,
    data: schemas.EmpresaCreate,
    db: Session = Depends(get_db)
):

    empresa = db.get(models.Empresa, empresa_id)

    if not empresa:
        raise HTTPException(404, "Empresa no encontrada")

    nuevo_nombre = data.nombre.strip().upper()

    existe = (
        db.query(models.Empresa)
        .filter(
            func.lower(models.Empresa.nombre) == nuevo_nombre.lower(),
            models.Empresa.id != empresa_id
        )
        .first()
    )

    if existe:
        raise HTTPException(400, "Ya existe otra empresa con ese nombre")

    empresa.nombre = nuevo_nombre
    empresa.numero_contacto = data.numero_contacto
    if data.anios_informados is not None:
        empresa.anios_informados = data.anios_informados

    db.commit()
    db.refresh(empresa)

    return empresa


# =====================================================
# ELIMINAR EMPRESA
# =====================================================

@router.delete("/{empresa_id}")
def eliminar_empresa(empresa_id: int, db: Session = Depends(get_db)):

    empresa = db.get(models.Empresa, empresa_id)

    if not empresa:
        raise HTTPException(404, "Empresa no encontrada")

    grupo_ids = [gid for (gid,) in db.query(models.Grupo.id).filter(models.Grupo.empresa_id == empresa_id).all()]
    if grupo_ids:
        anotacion_ids = [aid for (aid,) in db.query(models.AnotacionGrupo.id).filter(models.AnotacionGrupo.grupo_id.in_(grupo_ids)).all()]
        if anotacion_ids:
            comida_ids = [cid for (cid,) in db.query(models.ComidaGrupo.id).filter(models.ComidaGrupo.anotacion_id.in_(anotacion_ids)).all()]
            if comida_ids:
                db.query(models.Voucher).filter(models.Voucher.comida_id.in_(comida_ids)).delete(synchronize_session=False)
                db.query(models.ComidaGrupo).filter(models.ComidaGrupo.id.in_(comida_ids)).delete(synchronize_session=False)
            db.query(models.HotelGrupoSegmento).filter(models.HotelGrupoSegmento.anotacion_id.in_(anotacion_ids)).delete(synchronize_session=False)
            db.query(models.AnotacionGrupo).filter(models.AnotacionGrupo.id.in_(anotacion_ids)).delete(synchronize_session=False)
        asignacion_ids = [aid for (aid,) in db.query(models.Asignacion.id).filter(models.Asignacion.grupo_id.in_(grupo_ids)).all()]
        if asignacion_ids:
            db.query(models.Voucher).filter(models.Voucher.asignacion_id.in_(asignacion_ids)).delete(synchronize_session=False)
            db.query(models.Asignacion).filter(models.Asignacion.id.in_(asignacion_ids)).delete(synchronize_session=False)
        db.query(models.AsistenciaReal).filter(models.AsistenciaReal.grupo_id.in_(grupo_ids)).delete(synchronize_session=False)
        db.query(models.Grupo).filter(models.Grupo.id.in_(grupo_ids)).delete(synchronize_session=False)

    db.query(models.AsistenciaReal).filter(models.AsistenciaReal.empresa_id == empresa_id).delete(synchronize_session=False)
    db.query(models.Voucher).filter(models.Voucher.empresa_id == empresa_id).delete(synchronize_session=False)

    fecha_privada_ids = [fid for (fid,) in db.query(models.FechaEvento.id).filter(models.FechaEvento.empresa_privada_id == empresa_id).all()]
    if fecha_privada_ids:
        db.query(models.AsistenciaReal).filter(models.AsistenciaReal.fecha_evento_id.in_(fecha_privada_ids)).delete(synchronize_session=False)
        db.query(models.Voucher).filter(models.Voucher.fecha_evento_id.in_(fecha_privada_ids)).delete(synchronize_session=False)
        asignacion_privada_ids = [aid for (aid,) in db.query(models.Asignacion.id).filter(models.Asignacion.fecha_evento_id.in_(fecha_privada_ids)).all()]
        if asignacion_privada_ids:
            db.query(models.Voucher).filter(models.Voucher.asignacion_id.in_(asignacion_privada_ids)).delete(synchronize_session=False)
            db.query(models.Asignacion).filter(models.Asignacion.id.in_(asignacion_privada_ids)).delete(synchronize_session=False)
        db.query(models.FechaEvento).filter(models.FechaEvento.id.in_(fecha_privada_ids)).delete(synchronize_session=False)

    db.query(models.PagoHotel).filter(models.PagoHotel.empresa_id == empresa_id).delete(synchronize_session=False)
    db.query(models.ReservaHotel).filter(models.ReservaHotel.empresa_id == empresa_id).delete(synchronize_session=False)

    db.query(models.Pago).filter(models.Pago.empresa_id == empresa_id).delete(synchronize_session=False)
    db.query(models.FinanzasEmpresa).filter(models.FinanzasEmpresa.empresa_id == empresa_id).delete(synchronize_session=False)

    db.delete(empresa)
    db.commit()

    return {"ok": True}
