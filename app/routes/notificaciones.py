from fastapi import APIRouter, Depends, HTTPException, Query, status
from app.database import fetch_one, fetch_all, execute
from app.security import get_current_user
from app.models import DeviceRequest, NotificationCreateRequest

router = APIRouter(prefix="/v1", tags=["Dispositivos y Notificaciones"])


# ─── Dispositivos ──────────────────────────────────────────────────

@router.post("/dispositivos")
def registrar_dispositivo(
    data: DeviceRequest,
    user: dict = Depends(get_current_user),
):
    token = (data.expo_token or "").strip()
    if not token:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"error": "Token requerido", "code": "MISSING_TOKEN"},
        )

    plataforma = (data.plataforma or "").strip()[:20]

    existente = fetch_one(
        "SELECT id_dispositivo FROM app_dispositivos WHERE expo_token = ?",
        (token,),
    )

    if existente:
        execute(
            """UPDATE app_dispositivos
               SET id_usuario = ?, plataforma = ?, activo = 1, fecha_actualizacion = GETDATE()
               WHERE id_dispositivo = ?""",
            (user["id"], plataforma, existente["id_dispositivo"]),
        )
    else:
        execute(
            """INSERT INTO app_dispositivos (id_usuario, expo_token, plataforma)
               VALUES (?, ?, ?)""",
            (user["id"], token, plataforma),
        )

    return {"message": "Dispositivo registrado"}


@router.get("/dispositivos/{id_usuario}/tokens")
def obtener_tokens(id_usuario: int):
    """Devuelve los tokens activos de un usuario (uso interno entre servicios)."""
    tokens = fetch_all(
        "SELECT expo_token, plataforma FROM app_dispositivos WHERE id_usuario = ? AND activo = 1",
        (id_usuario,),
    )
    return tokens


# ─── Notificaciones ────────────────────────────────────────────────

@router.get("/notificaciones")
def listar_notificaciones(
    user: dict = Depends(get_current_user),
    page: int = Query(1, ge=1),
    per_page: int = Query(20, ge=1, le=50),
):
    offset = (page - 1) * per_page

    total = fetch_one(
        "SELECT COUNT(*) AS cnt FROM app_notificaciones WHERE id_usuario = ?",
        (user["id"],),
    )
    no_leidas = fetch_one(
        "SELECT COUNT(*) AS cnt FROM app_notificaciones WHERE id_usuario = ? AND leida = 0",
        (user["id"],),
    )

    items = fetch_all(
        """SELECT id_notificacion, id_usuario, id_paciente, tipo, titulo, mensaje,
                  datos, leida, fecha_creacion
           FROM app_notificaciones
           WHERE id_usuario = ?
           ORDER BY fecha_creacion DESC
           OFFSET ? ROWS FETCH NEXT ? ROWS ONLY""",
        (user["id"], offset, per_page),
    )

    return {
        "data": items,
        "total": total["cnt"] if total else 0,
        "no_leidas": no_leidas["cnt"] if no_leidas else 0,
        "page": page,
        "per_page": per_page,
        "pages": -(-(total["cnt"] if total else 1) // per_page),
    }


@router.post("/notificaciones")
def crear_notificacion(data: NotificationCreateRequest):
    """Crea una notificación (uso interno entre servicios)."""
    execute(
        """INSERT INTO app_notificaciones (id_usuario, id_paciente, tipo, titulo, mensaje, datos)
           VALUES (?, ?, ?, ?, ?, ?)""",
        (data.id_usuario, data.id_paciente, data.tipo, data.titulo, data.mensaje, data.datos),
    )
    return {"message": "Notificación creada"}


@router.put("/notificaciones/{id_notificacion}/leida")
def marcar_leida(
    id_notificacion: int,
    user: dict = Depends(get_current_user),
):
    execute(
        "UPDATE app_notificaciones SET leida = 1 WHERE id_notificacion = ? AND id_usuario = ?",
        (id_notificacion, user["id"]),
    )
    return {"message": "Notificación marcada como leída"}
