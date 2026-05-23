import json
import os
from fastapi import APIRouter, Depends, HTTPException, status, Request
from fastapi.responses import JSONResponse
from app.database import fetch_one, fetch_all, execute
from app.security import (
    get_current_user,
    verify_paciente_access,
    get_pacientes_vinculados,
)
from app.models import (
    PacienteUpdateRequest,
    ContactosUpdateRequest,
    UserUpdateRequest,
)
from datetime import datetime

router = APIRouter(prefix="/v1", tags=["Pacientes"])


# ─── Perfil usuario ───────────────────────────────────────────────

@router.get("/me")
def perfil_usuario(user: dict = Depends(get_current_user)):
    usuario = fetch_one(
        """SELECT id_usuario AS id, email, nombre, activo, ultima_sesion, fecha_creacion
           FROM app_usuarios WHERE id_usuario = ?""",
        (user["id"],),
    )
    if not usuario:
        raise HTTPException(status_code=404, detail={"error": "Usuario no encontrado", "code": "USER_NOT_FOUND"})

    usuario["pacientes"] = get_pacientes_vinculados(user["id"])
    return usuario


@router.put("/me")
def actualizar_usuario(
    data: UserUpdateRequest,
    user: dict = Depends(get_current_user),
):
    email = (data.email or "").strip().lower()

    if not email or len(email) < 5:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"error": "Email inválido", "code": "INVALID_EMAIL"},
        )

    existente = fetch_one(
        "SELECT id_usuario FROM app_usuarios WHERE email = ? AND id_usuario <> ?",
        (email, user["id"]),
    )
    if existente:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={"error": "El email ya está en uso", "code": "EMAIL_IN_USE"},
        )

    execute(
        "UPDATE app_usuarios SET email = ?, fecha_edicion = GETDATE() WHERE id_usuario = ?",
        (email, user["id"]),
    )

    return {"message": "Perfil actualizado", "email": email}


# ─── Paciente ─────────────────────────────────────────────────────

@router.get("/pacientes/{id_paciente}")
def paciente_perfil(
    id_paciente: int = Depends(verify_paciente_access),
):
    paciente = fetch_one(
        """SELECT id_paciente AS id, folio_paciente AS folio, nombre_paciente AS nombre,
                  apellidos_paciente AS apellidos, genero_paciente AS genero,
                  fecha_nacimiento_paciente AS fecha_nacimiento, lugar_nacimiento_paciente AS lugar_nacimiento,
                  cc_paciente AS cc, grupo_etnico_paciente AS grupo_etnico,
                  estado_civil_paciente AS estado_civil, ocupacion_paciente AS ocupacion,
                  tipo_sangre_paciente AS tipo_sangre, tipo_paciente,
                  organizacion_paciente AS organizacion_id, estado_residencia_paciente AS estado_residencia,
                  direccion_exacta_paciente AS direccion, foto_paciente AS foto
           FROM pacientes WHERE id_paciente = ? AND borrado_logico = 0""",
        (id_paciente,),
    )
    if not paciente:
        raise HTTPException(status_code=404, detail={"error": "Paciente no encontrado", "code": "PATIENT_NOT_FOUND"})

    # Catálogos
    genero_desc = fetch_one(
        "SELECT descripcion_catalogo FROM catalogos WHERE clase_catalogo = 'genero' AND valorint_catalogo = ? AND borrado_logico = 0",
        (paciente["genero"],),
    )
    paciente["genero_desc"] = genero_desc["descripcion_catalogo"] if genero_desc else None

    tipo_desc = fetch_one(
        "SELECT descripcion_catalogo FROM catalogos WHERE clase_catalogo = 'tipo_paciente' AND valorint_catalogo = ? AND borrado_logico = 0",
        (paciente["tipo_paciente"],),
    )
    paciente["tipo_paciente_desc"] = tipo_desc["descripcion_catalogo"] if tipo_desc else None

    org = fetch_one(
        "SELECT nombre_organizacion FROM organizaciones WHERE id_organizacion = ? AND borrado_logico = 0",
        (paciente["organizacion_id"],),
    )
    paciente["organizacion_nombre"] = org["nombre_organizacion"] if org else None

    # Contactos
    contactos = fetch_all(
        """SELECT id_contacto AS id, tipo_contacto AS tipo, tipo_telefono, lada_contacto AS lada,
                  telefono_contacto AS telefono, correo_contacto AS correo, nombre_contacto AS nombre,
                  parentesco_contacto AS parentesco, nota_contacto AS nota
           FROM pacientes_contactos WHERE id_paciente = ? AND borrado_logico = 0""",
        (id_paciente,),
    )
    paciente["contactos"] = contactos or []

    return paciente


@router.put("/pacientes/{id_paciente}")
def paciente_actualizar(
    data: PacienteUpdateRequest,
    id_paciente: int = Depends(verify_paciente_access),
):
    field_map = {
        "direccion": "direccion_exacta_paciente",
        "estado_residencia": "estado_residencia_paciente",
        "ocupacion": "ocupacion_paciente",
        "cc": "cc_paciente",
    }

    updates = []
    params = []
    for json_key, db_col in field_map.items():
        val = getattr(data, json_key, None)
        if val is not None:
            updates.append(f"{db_col} = ?")
            params.append(val)

    if not updates:
        raise HTTPException(status_code=400, detail={"error": "Sin campos para actualizar", "code": "NO_FIELDS"})

    params.append(id_paciente)
    execute(f"UPDATE pacientes SET {', '.join(updates)} WHERE id_paciente = ?", tuple(params))
    return {"message": "Perfil actualizado"}


# ─── Citas ────────────────────────────────────────────────────────

@router.get("/pacientes/{id_paciente}/citas")
def paciente_citas(
    id_paciente: int = Depends(verify_paciente_access),
    estado: str = "todas",
    page: int = 1,
    per_page: int = 20,
):
    offset = (page - 1) * per_page

    base = """SELECT id_cita AS id, fecha_inicio_cita AS fecha_inicio, fecha_termino_cita AS fecha_termino,
                     motivo_cita AS motivo, notas_internas AS notas, videollamada, color_cita AS color,
                     id_doctor, dbo.nombre_doctor(id_doctor) AS nombre_doctor,
                     CASE WHEN GETDATE() > fecha_termino_cita THEN 'completada'
                          WHEN GETDATE() >= fecha_inicio_cita THEN 'en_curso'
                          ELSE 'pendiente' END AS estatus
              FROM citas WHERE id_paciente = ? AND borrado_logico = 0"""
    count_q = "SELECT COUNT(*) AS total FROM citas WHERE id_paciente = ? AND borrado_logico = 0"
    params = [id_paciente]

    if estado == "pendientes":
        base += " AND GETDATE() < fecha_termino_cita"
        count_q += " AND GETDATE() < fecha_termino_cita"
    elif estado == "pasadas":
        base += " AND GETDATE() > fecha_termino_cita"
        count_q += " AND GETDATE() > fecha_termino_cita"

    base += " ORDER BY fecha_inicio_cita DESC OFFSET ? ROWS FETCH NEXT ? ROWS ONLY"
    params.extend([offset, per_page])

    citas = fetch_all(base, tuple(params)) or []
    total = fetch_one(count_q, (id_paciente,))["total"]

    return {
        "data": citas,
        "total": total,
        "page": page,
        "per_page": per_page,
        "pages": (total + per_page - 1) // per_page if per_page > 0 else 1,
    }


@router.get("/pacientes/{id_paciente}/citas/{id_cita}")
def cita_detalle(
    id_paciente: int = Depends(verify_paciente_access),
    id_cita: int = 0,
):
    cita = fetch_one(
        """SELECT id_cita AS id, fecha_inicio_cita AS fecha_inicio, fecha_termino_cita AS fecha_termino,
                  motivo_cita AS motivo, notas_internas AS notas, videollamada, color_cita AS color,
                  id_doctor, dbo.nombre_doctor(id_doctor) AS nombre_doctor,
                  CASE WHEN GETDATE() > fecha_termino_cita THEN 'completada'
                       WHEN GETDATE() >= fecha_inicio_cita THEN 'en_curso'
                       ELSE 'pendiente' END AS estatus
           FROM citas WHERE id_cita = ? AND id_paciente = ? AND borrado_logico = 0""",
        (id_cita, id_paciente),
    )
    if not cita:
        raise HTTPException(status_code=404, detail={"error": "Cita no encontrada", "code": "APPOINTMENT_NOT_FOUND"})
    return cita


# ─── Estudios ─────────────────────────────────────────────────────

@router.get("/pacientes/{id_paciente}/estudios")
def paciente_estudios(
    id_paciente: int = Depends(verify_paciente_access),
    page: int = 1,
    per_page: int = 20,
):
    offset = (page - 1) * per_page

    estudios = fetch_all(
        """SELECT id_laboratorio AS id, id_paciente, tipo_laboratorio AS tipo,
                  dbo.nombre_catalogo('estudios_catalogo', '', tipo_laboratorio) AS tipo_desc,
                  dbo.convertir_fecha(fecha_laboratorio) AS fecha, encargado_laboratorio AS encargado,
                  descripcion_laboratorio AS descripcion,
                  CASE WHEN documento_laboratorio IS NOT NULL AND documento_laboratorio != '' THEN 1 ELSE 0 END AS tiene_documento
           FROM laboratorios
           WHERE id_paciente = ? AND borrado_logico = 0
           ORDER BY fecha_laboratorio DESC
           OFFSET ? ROWS FETCH NEXT ? ROWS ONLY""",
        (id_paciente, offset, per_page),
    ) or []

    total = fetch_one(
        "SELECT COUNT(*) AS total FROM laboratorios WHERE id_paciente = ? AND borrado_logico = 0",
        (id_paciente,),
    )["total"]

    return {
        "data": estudios,
        "total": total,
        "page": page,
        "per_page": per_page,
        "pages": (total + per_page - 1) // per_page if per_page > 0 else 1,
    }


@router.get("/pacientes/{id_paciente}/estudios/{id_estudio}")
def estudio_detalle(
    id_paciente: int = Depends(verify_paciente_access),
    id_estudio: int = 0,
):
    estudio = fetch_one(
        """SELECT id_laboratorio AS id, id_paciente, tipo_laboratorio AS tipo,
                  dbo.nombre_catalogo('estudios_catalogo', '', tipo_laboratorio) AS tipo_desc,
                  dbo.convertir_fecha(fecha_laboratorio) AS fecha, encargado_laboratorio AS encargado,
                  descripcion_laboratorio AS descripcion, documento_laboratorio AS documento
           FROM laboratorios WHERE id_laboratorio = ? AND id_paciente = ? AND borrado_logico = 0""",
        (id_estudio, id_paciente),
    )
    if not estudio:
        raise HTTPException(status_code=404, detail={"error": "Estudio no encontrado", "code": "STUDY_NOT_FOUND"})
    return estudio


# ─── Antecedentes ─────────────────────────────────────────────────

@router.get("/pacientes/{id_paciente}/antecedentes")
def paciente_antecedentes(
    id_paciente: int = Depends(verify_paciente_access),
):
    def parse_json(v):
        if v in (None, "", "null"):
            return {}
        try:
            return json.loads(v) if isinstance(v, str) else v
        except Exception:
            return {}

    def parse_csv(v):
        if not v:
            return []
        return [x.strip() for x in str(v).split(",") if x.strip()]

    result = {}

    # Perinatales
    p = fetch_one(
        """SELECT id_antecedente, id_paciente, estatus_antecedente AS estatus,
                  semanas_gestional, dias_gestional, peso_antropometricos AS peso,
                  talla_antropometricos AS talla, cef_antropometricos AS cef,
                  edad_gestacional, peso_gestacional, notas_antecedentes AS notas,
                  apgar_perinatal AS apgar, clasificacion_neonatal
           FROM antecedentes_perinatales WHERE id_paciente = ?""",
        (id_paciente,),
    )
    result["perinatales"] = p
    result["perinatales_apgar_radios"] = parse_json(p.get("apgar")) if p else {}
    result["perinatales_clasificacion"] = parse_csv(p.get("clasificacion_neonatal")) if p else []

    # Madre
    m = fetch_one(
        """SELECT id_antecedente, id_paciente, estatus_antecedente AS estatus,
                  gestas_antecedentes AS gestas, abortos_antecedentes AS abortos,
                  partos_antecedentes AS partos, cesareas_antecedentes AS cesareas,
                  edad_embarazo, talla_madre, talla_padre, evolucion_embarazo AS evolucion,
                  medico_obstetra, terminacion_parto, notas_antecedentes AS notas
           FROM antecedentes_madre WHERE id_paciente = ?""",
        (id_paciente,),
    )
    result["madre"] = m

    # Planificación
    pl = fetch_one(
        """SELECT id_antecedente, id_paciente, estatus_antecedente AS estatus,
                  metodos_planificacion AS metodos, datos_planificacion AS datos,
                  notas_antecedentes AS notas
           FROM antecedentes_planificacion WHERE id_paciente = ?""",
        (id_paciente,),
    )
    result["planificacion"] = pl
    result["planificacion_metodos"] = parse_csv(pl.get("metodos")) if pl else []
    result["planificacion_datos"] = parse_json(pl.get("datos")) if pl else {}

    # Menstruación
    men = fetch_one(
        """SELECT id_antecedente, id_paciente, estatus_antecedente AS estatus,
                  frecuencia_antecedente AS frecuencia, dismenorrea_antecedente AS dismenorrea,
                  notas_antecedentes AS notas
           FROM antecedentes_menstruales WHERE id_paciente = ?""",
        (id_paciente,),
    )
    result["menstruacion"] = men

    # Embarazos
    emb = fetch_one(
        """SELECT id_antecedente, id_paciente, estatus_antecedente AS estatus,
                  gestas_antecedentes AS gestas, partos_antecedentes AS partos,
                  abortos_antecedentes AS abortos, obitos_antecedentes AS obitos,
                  cesareas_antecedentes AS cesareas, vivos_antecedentes AS vivos,
                  muertos_antecedentes AS muertos, embarazos_antecedentes AS embarazos,
                  notas_antecedentes AS notas
           FROM antecedentes_embarazos WHERE id_paciente = ?""",
        (id_paciente,),
    )
    result["embarazos"] = emb
    result["embarazos_detalle"] = parse_json(emb.get("embarazos")) if emb else {}

    # Familiares patológicos
    fam = fetch_one(
        """SELECT id_antecedente, id_paciente, estatus_patologia AS estatus,
                  patologias_padecidas AS patologias, familiares_patologia AS familiares,
                  notas_antecedentes AS notas
           FROM antecedentes_familiares_patologicos WHERE id_paciente = ?""",
        (id_paciente,),
    )
    result["familiares_patologicos"] = fam
    result["familiares_patologicos_lista"] = parse_csv(fam.get("patologias")) if fam else []
    result["familiares_patologicos_familiares"] = parse_json(fam.get("familiares")) if fam else []

    # Patológicos
    pat = fetch_one(
        """SELECT id_antecedente, id_paciente, estatus_patologia AS estatus,
                  patologias_padecidas AS patologias, medicamentos_tratamientos_patologia AS tratamientos,
                  notas_antecedentes AS notas
           FROM antecedentes_patologicos WHERE id_paciente = ?""",
        (id_paciente,),
    )
    result["patologicos"] = pat
    result["patologicos_lista"] = parse_csv(pat.get("patologias")) if pat else []
    result["patologicos_tratamientos"] = parse_json(pat.get("tratamientos")) if pat else []

    # Alergias
    al = fetch_one(
        """SELECT id_antecedente, id_paciente, estatus_alergia AS estatus,
                  alergeno_antecedente AS alergenos, notas_antecedentes AS notas
           FROM antecedentes_alergias WHERE id_paciente = ?""",
        (id_paciente,),
    )
    result["alergias"] = al
    result["alergias_lista"] = parse_json(al.get("alergenos")) if al else []

    # Cirugías
    cir = fetch_one(
        """SELECT id_antecedente, id_paciente, estatus_antecedente AS estatus,
                  cirugia_antecedente AS cirugias, notas_antecedentes AS notas
           FROM antecedentes_cirugias_hospitalizaciones WHERE id_paciente = ?""",
        (id_paciente,),
    )
    result["cirugias"] = cir
    result["cirugias_lista"] = parse_json(cir.get("cirugias")) if cir else []

    # Inmunizaciones
    inm = fetch_one(
        """SELECT id_antecedente, id_paciente, estatus_antecedente AS estatus,
                  inmunizacion_antecedente AS inmunizaciones, notas_inmunizacion AS notas,
                  dia_inmunizacion AS fecha
           FROM antecedentes_inmunizaciones WHERE id_paciente = ?""",
        (id_paciente,),
    )
    result["inmunizaciones"] = inm
    result["inmunizaciones_lista"] = parse_json(inm.get("inmunizaciones")) if inm else []

    # Tabaco
    tab = fetch_one(
        """SELECT id_antecedente, id_paciente, estatus_antecedente AS estatus,
                  cigarros_dia, ejercicio_fumando, notas_antecedentes AS notas
           FROM antecedentes_tabaco WHERE id_paciente = ?""",
        (id_paciente,),
    )
    result["tabaco"] = tab

    # Alcohol
    alc = fetch_one(
        """SELECT id_antecedente, id_paciente, estatus_antecedente AS estatus,
                  tiempo_consumo, informacion_bebida AS info_bebida,
                  notas_antecedentes AS notas, otro_tiempo_consumo AS otro_tiempo
           FROM antecedentes_alcohol WHERE id_paciente = ?""",
        (id_paciente,),
    )
    result["alcohol"] = alc
    result["alcohol_detalle"] = parse_json(alc.get("info_bebida")) if alc else {}

    # Drogas
    drog = fetch_one(
        """SELECT id_antecedente, id_paciente, estatus_antecedente AS estatus,
                  drogas_consumidas AS drogas, informacion_drogas AS info_drogas,
                  notas_antecedentes AS notas
           FROM antecedentes_drogas WHERE id_paciente = ?""",
        (id_paciente,),
    )
    result["drogas"] = drog
    result["drogas_lista"] = parse_csv(drog.get("drogas")) if drog else []
    result["drogas_detalle"] = parse_json(drog.get("info_drogas")) if drog else {}

    # Actividad física
    act = fetch_one(
        """SELECT id_antecedente, id_paciente, estatus_antecedente AS estatus,
                  informacion_actividad AS info_actividad, notas_antecedentes AS notas
           FROM antecedentes_actividad_fisica WHERE id_paciente = ?""",
        (id_paciente,),
    )
    result["actividad_fisica"] = act
    result["actividad_detalle"] = parse_json(act.get("info_actividad")) if act else {}

    # Laborales
    lab = fetch_one(
        """SELECT id_antecedente, id_paciente, estatus_antecedente AS estatus,
                  trabajos_antecedentes AS trabajos
           FROM antecedentes_laborales WHERE id_paciente = ?""",
        (id_paciente,),
    )
    result["laborales"] = lab
    result["laborales_detalle"] = parse_json(lab.get("trabajos")) if lab else {}

    # Preguntas personalizadas
    preg = fetch_one(
        "SELECT pregunta_antecedente FROM antecedentes_preguntas WHERE id_paciente = ?",
        (id_paciente,),
    )
    result["preguntas_personalizadas"] = parse_json(preg.get("pregunta_antecedente")) if preg else {}

    return result


# ─── Contactos ────────────────────────────────────────────────────

@router.put("/pacientes/{id_paciente}/contactos")
def paciente_contactos(
    data: ContactosUpdateRequest,
    id_paciente: int = Depends(verify_paciente_access),
):
    now = datetime.now()
    for c in data.contactos:
        if c.id:
            execute(
                """UPDATE pacientes_contactos SET tipo_contacto = ?, tipo_telefono = ?,
                   lada_contacto = ?, telefono_contacto = ?, correo_contacto = ?,
                   nombre_contacto = ?, parentesco_contacto = ?, nota_contacto = ?,
                   fecha_edicion = ?
                   WHERE id_contacto = ? AND id_paciente = ?""",
                (c.tipo, c.tipo_telefono, c.lada, c.telefono, c.correo,
                 c.nombre, c.parentesco, c.nota, now, c.id, id_paciente),
            )
        else:
            execute(
                """INSERT INTO pacientes_contactos (id_paciente, tipo_contacto, tipo_telefono,
                   lada_contacto, telefono_contacto, correo_contacto, nombre_contacto,
                   parentesco_contacto, nota_contacto, fecha_creacion)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (id_paciente, c.tipo, c.tipo_telefono, c.lada, c.telefono, c.correo,
                 c.nombre, c.parentesco, c.nota, now),
            )

    return {"message": "Contactos actualizados"}
