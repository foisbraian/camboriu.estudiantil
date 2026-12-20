from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from database import get_db
import models, schemas

router = APIRouter(prefix="/grupos", tags=["Grupos"])


@router.post("/")
def crear_grupo(data: schemas.GrupoCreate, db: Session = Depends(get_db)):
    data_dict = data.dict()
    data_dict["sunset_acceso"] = False
    if "parque_acceso" not in data_dict or data_dict["parque_acceso"] is None:
        data_dict["parque_acceso"] = False
    if data_dict.get("cantidad_celiacos") is None:
        data_dict["cantidad_celiacos"] = 0
    g = models.Grupo(**data_dict)
    db.add(g)
    db.commit()
    return g

@router.get("/empresa/{empresa_id}")
def grupos_por_empresa(empresa_id: int, db: Session = Depends(get_db)):
    return db.query(models.Grupo).filter(
        models.Grupo.empresa_id == empresa_id
    ).all()


@router.put("/{grupo_id}")
def editar_grupo(grupo_id: int, data: schemas.GrupoUpdate, db: Session = Depends(get_db)):
    grupo = db.get(models.Grupo, grupo_id)
    if not grupo:
        from fastapi import HTTPException
        raise HTTPException(404, "Grupo no encontrado")

    # Si se modifican las fechas de estadía, validar que no queden asignaciones huérfanas/fantasmas
    fechas_cambiaron = (grupo.fecha_entrada != data.fecha_entrada) or (grupo.fecha_salida != data.fecha_salida)
    if fechas_cambiaron and grupo.asignaciones:
        asignaciones_fuera = []
        for a in grupo.asignaciones:
            if not a.fecha_evento:
                continue
            f_asig = a.fecha_evento.fecha
            tipo = (a.fecha_evento.evento.tipo or "").upper() if a.fecha_evento.evento else ""
            es_zac_salida = (tipo == "ZACARIAS" and data.zacarias_ultimo_dia and f_asig == data.fecha_salida)
            if not es_zac_salida and not (data.fecha_entrada <= f_asig < data.fecha_salida):
                nom = a.fecha_evento.evento.nombre if a.fecha_evento.evento else f"Evento #{a.fecha_evento_id}"
                asignaciones_fuera.append(f"{nom} ({f_asig})")

        if asignaciones_fuera:
            from fastapi import HTTPException
            lista_preview = ", ".join(asignaciones_fuera[:4])
            extra = f" y {len(asignaciones_fuera) - 4} más" if len(asignaciones_fuera) > 4 else ""
            raise HTTPException(
                400,
                f"No se pueden cambiar las fechas del grupo porque tiene {len(asignaciones_fuera)} asignación(es) que quedarían fuera del nuevo rango: {lista_preview}{extra}. Modificá o quitá esas asignaciones primero."
            )

    # Update fields
    grupo.nombre = data.nombre
    # grupo.empresa_id = data.empresa_id # No permitimos mover de empresa por ahora, o si? Mejor no tocarlo si no hace falta.
    # Pero el schema lo trae. Si el usuario lo manda distinto, podria romper.
    # Asumimos que el front manda el mismo empresa_id.
    
    grupo.cantidad_estudiantes = data.cantidad_estudiantes
    grupo.cantidad_padres = data.cantidad_padres
    grupo.cantidad_guias = data.cantidad_guias
    
    grupo.fecha_entrada = data.fecha_entrada
    grupo.fecha_salida = data.fecha_salida
    
    grupo.discos_compradas = data.discos_compradas
    grupo.discos_opcionales = data.discos_opcionales
    grupo.permite_alcohol = data.permite_alcohol
    grupo.es_mix_grupo = data.es_mix_grupo
    
    grupo.parque_acceso = data.parque_acceso
    grupo.parque_con_comida = data.parque_con_comida
    
    grupo.campamento_acceso = data.campamento_acceso
    grupo.campamento_con_comida = data.campamento_con_comida

    grupo.zacarias_acceso = data.zacarias_acceso
    grupo.zacarias_con_comida = data.zacarias_con_comida
    grupo.zacarias_ultimo_dia = data.zacarias_ultimo_dia
    
    grupo.pool_acceso = data.pool_acceso
    grupo.pool_con_comida = data.pool_con_comida
    grupo.cena_velas = data.cena_velas
    grupo.bar_hielo = data.bar_hielo
    grupo.pagantes_finales = data.pagantes_finales
    grupo.pagantes_finales_disco = data.pagantes_finales_disco
    grupo.pagantes_finales_parque = data.pagantes_finales_parque
    grupo.pagantes_finales_campamento = data.pagantes_finales_campamento
    grupo.pagantes_finales_zacarias = data.pagantes_finales_zacarias
    grupo.pagantes_finales_pool = data.pagantes_finales_pool
    grupo.pagantes_finales_cena = data.pagantes_finales_cena
    grupo.pagantes_finales_hielo = data.pagantes_finales_hielo
    grupo.pagantes_finales_combo = data.pagantes_finales_combo

    grupo.surf_acceso = data.surf_acceso
    grupo.unipraias_acceso = data.unipraias_acceso
    grupo.beto_acceso = data.beto_acceso
    grupo.barco_acceso = data.barco_acceso
    grupo.cristo_acceso = data.cristo_acceso
    grupo.sunset_acceso = False
    grupo.quinta_comida_acceso = data.quinta_comida_acceso
    grupo.multiparque_acceso = data.multiparque_acceso
    grupo.parador_acceso = data.parador_acceso

    grupo.pagantes_finales_surf = data.pagantes_finales_surf
    grupo.pagantes_finales_unipraias = data.pagantes_finales_unipraias
    grupo.pagantes_finales_beto = data.pagantes_finales_beto
    grupo.pagantes_finales_barco = data.pagantes_finales_barco
    grupo.pagantes_finales_cristo = data.pagantes_finales_cristo
    grupo.pagantes_finales_sunset = data.pagantes_finales_sunset
    grupo.pagantes_finales_quinta_comida = data.pagantes_finales_quinta_comida
    grupo.pagantes_finales_multiparque = data.pagantes_finales_multiparque
    grupo.pagantes_finales_disco_opcional = data.pagantes_finales_disco_opcional
    grupo.disco_opcional_estudiantes = data.disco_opcional_estudiantes
    grupo.disco_opcional_padres = data.disco_opcional_padres
    grupo.disco_opcional_guias = data.disco_opcional_guias

    if "cantidad_celiacos" in data.model_fields_set:
        grupo.cantidad_celiacos = data.cantidad_celiacos or 0
    if "restricciones_alimentarias" in data.model_fields_set:
        grupo.restricciones_alimentarias = data.restricciones_alimentarias
    if "notas_quinta_comida" in data.model_fields_set:
        grupo.notas_quinta_comida = data.notas_quinta_comida
    if "contacto_grupo" in data.model_fields_set:
        grupo.contacto_grupo = data.contacto_grupo

    db.commit()
    db.refresh(grupo)
    return grupo

@router.delete("/{grupo_id}")
def eliminar_grupo(grupo_id: int, db: Session = Depends(get_db)):
    grupo = db.get(models.Grupo, grupo_id)
    if not grupo:
        from fastapi import HTTPException
        raise HTTPException(404, "Grupo no encontrado")

    db.query(models.AsistenciaReal).filter(models.AsistenciaReal.grupo_id == grupo_id).delete(synchronize_session=False)
    db.delete(grupo)
    db.commit()
    return {"ok": True}

@router.post("/migracion-nuevos-eventos")
def migracion_nuevos_eventos(db: Session = Depends(get_db)):
    from sqlalchemy import text
    comandos = [
        "ALTER TABLE grupos ADD COLUMN surf_acceso BOOLEAN DEFAULT FALSE",
        "ALTER TABLE grupos ADD COLUMN unipraias_acceso BOOLEAN DEFAULT FALSE",
        "ALTER TABLE grupos ADD COLUMN beto_acceso BOOLEAN DEFAULT FALSE",
        "ALTER TABLE grupos ADD COLUMN barco_acceso BOOLEAN DEFAULT FALSE",
        "ALTER TABLE grupos ADD COLUMN cristo_acceso BOOLEAN DEFAULT FALSE",
        "ALTER TABLE grupos ADD COLUMN sunset_acceso BOOLEAN DEFAULT FALSE",
        "ALTER TABLE grupos ADD COLUMN pagantes_finales_surf INTEGER",
        "ALTER TABLE grupos ADD COLUMN pagantes_finales_unipraias INTEGER",
        "ALTER TABLE grupos ADD COLUMN pagantes_finales_beto INTEGER",
        "ALTER TABLE grupos ADD COLUMN pagantes_finales_barco INTEGER",
        "ALTER TABLE grupos ADD COLUMN pagantes_finales_cristo INTEGER",
        "ALTER TABLE grupos ADD COLUMN pagantes_finales_sunset INTEGER",
        "ALTER TABLE finanzas_empresa ADD COLUMN precio_surf INTEGER DEFAULT 0",
        "ALTER TABLE finanzas_empresa ADD COLUMN precio_unipraias INTEGER DEFAULT 0",
        "ALTER TABLE finanzas_empresa ADD COLUMN precio_beto INTEGER DEFAULT 0",
        "ALTER TABLE finanzas_empresa ADD COLUMN precio_barco INTEGER DEFAULT 0",
        "ALTER TABLE finanzas_empresa ADD COLUMN precio_cristo INTEGER DEFAULT 0",
        "ALTER TABLE finanzas_empresa ADD COLUMN precio_sunset INTEGER DEFAULT 0",
        "ALTER TABLE finanzas_empresa ADD COLUMN combo_surf BOOLEAN DEFAULT FALSE",
        "ALTER TABLE finanzas_empresa ADD COLUMN combo_unipraias BOOLEAN DEFAULT FALSE",
        "ALTER TABLE finanzas_empresa ADD COLUMN combo_beto BOOLEAN DEFAULT FALSE",
        "ALTER TABLE finanzas_empresa ADD COLUMN combo_barco BOOLEAN DEFAULT FALSE",
        "ALTER TABLE finanzas_empresa ADD COLUMN combo_cristo BOOLEAN DEFAULT FALSE",
        "ALTER TABLE finanzas_empresa ADD COLUMN combo_sunset BOOLEAN DEFAULT FALSE",
        "ALTER TABLE grupos ADD COLUMN quinta_comida_acceso BOOLEAN DEFAULT FALSE",
        "ALTER TABLE grupos ADD COLUMN pagantes_finales_quinta_comida INTEGER",
        "ALTER TABLE finanzas_empresa ADD COLUMN precio_quinta_comida INTEGER DEFAULT 0",
        "ALTER TABLE finanzas_empresa ADD COLUMN combo_quinta_comida BOOLEAN DEFAULT FALSE",
    ]
    for c in comandos:
        try:
            db.execute(text(c))
        except Exception as e:
            print(f"Skipping {c}: {e}")
    db.commit()
    return {"ok": True}
