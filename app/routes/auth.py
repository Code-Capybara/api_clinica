import uuid
from datetime import datetime, timedelta
from fastapi import APIRouter, HTTPException, Depends, status
from app.config import get_settings, Settings
from app.database import fetch_one, execute
from app.security import (
    hash_password,
    verify_password,
    create_token,
    get_current_user,
    get_pacientes_vinculados,
)
from app.models import (
    LoginRequest,
    LoginResponse,
    RefreshResponse,
    RecuperarRequest,
    RestablecerRequest,
    PasswordChangeRequest,
)

router = APIRouter(prefix="/v1/auth", tags=["Auth"])


@router.post("/login")
def login(data: LoginRequest, settings: Settings = Depends(get_settings)):
    email = (data.email or "").strip().lower()
    password = (data.password or "").strip()

    if not email or not password:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"error": "Email y contraseña requeridos", "code": "MISSING_FIELDS"},
        )

    usuario = fetch_one(
        "SELECT id_usuario, email, nombre, activo, password_hash FROM app_usuarios WHERE email = ?",
        (email,),
    )

    if not usuario:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"error": "Credenciales inválidas", "code": "INVALID_CREDENTIALS"},
        )

    if not verify_password(password, usuario["password_hash"]):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"error": "Credenciales inválidas", "code": "INVALID_CREDENTIALS"},
        )

    if usuario["activo"] != 1:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={"error": "Cuenta desactivada. Contacte a la clínica.", "code": "ACCOUNT_DISABLED"},
        )

    usuario_id = usuario["id_usuario"]
    token = create_token(usuario_id, email, settings)

    execute(
        "UPDATE app_usuarios SET ultima_sesion = GETDATE() WHERE id_usuario = ?",
        (usuario_id,),
    )

    pacientes = get_pacientes_vinculados(usuario_id)

    return {
        "token": token,
        "expires_in": settings.access_token_expire_minutes * 60,
        "usuario": {
            "id": usuario_id,
            "email": usuario["email"],
            "nombre": usuario["nombre"],
        },
        "pacientes": pacientes,
    }


@router.post("/refresh")
def refresh(user: dict = Depends(get_current_user), settings: Settings = Depends(get_settings)):
    token = create_token(user["id"], user["email"], settings)
    return {"token": token, "expires_in": settings.access_token_expire_minutes * 60}


@router.post("/recuperar")
def recuperar(data: RecuperarRequest):
    email = (data.email or "").strip().lower()
    if not email:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"error": "Email requerido", "code": "MISSING_FIELDS"},
        )

    usuario = fetch_one(
        "SELECT id_usuario FROM app_usuarios WHERE email = ? AND activo = 1",
        (email,),
    )

    if usuario:
        token_rec = str(uuid.uuid4())
        expiracion = datetime.now() + timedelta(hours=1)
        execute(
            "UPDATE app_usuarios SET token_recuperacion = ?, token_recuperacion_exp = ? WHERE id_usuario = ?",
            (token_rec, expiracion, usuario["id_usuario"]),
        )

    return {"message": "Si el email está registrado, recibirá instrucciones de recuperación."}


@router.post("/restablecer")
def restablecer(data: RestablecerRequest):
    token_rec = (data.token or "").strip()
    new_password = (data.password or "").strip()

    if not token_rec or not new_password:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"error": "Token y nueva contraseña requeridos", "code": "MISSING_FIELDS"},
        )

    if len(new_password) < 6:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"error": "La contraseña debe tener al menos 6 caracteres", "code": "WEAK_PASSWORD"},
        )

    usuario = fetch_one(
        """SELECT id_usuario FROM app_usuarios
           WHERE token_recuperacion = ? AND token_recuperacion_exp > GETDATE() AND activo = 1""",
        (token_rec,),
    )

    if not usuario:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"error": "Token inválido o expirado", "code": "INVALID_TOKEN"},
        )

    new_hash = hash_password(new_password)
    execute(
        """UPDATE app_usuarios SET password_hash = ?, token_recuperacion = NULL,
           token_recuperacion_exp = NULL WHERE id_usuario = ?""",
        (new_hash, usuario["id_usuario"]),
    )

    return {"message": "Contraseña restablecida exitosamente."}


@router.put("/me/password")
def cambiar_password(
    data: PasswordChangeRequest,
    user: dict = Depends(get_current_user),
):
    current = (data.current_password or "").strip()
    new = (data.new_password or "").strip()

    if not current or not new:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"error": "Contraseñas requeridas", "code": "MISSING_FIELDS"},
        )

    if len(new) < 6:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"error": "Mínimo 6 caracteres", "code": "WEAK_PASSWORD"},
        )

    usuario = fetch_one(
        "SELECT password_hash FROM app_usuarios WHERE id_usuario = ?",
        (user["id"],),
    )

    if not usuario or not verify_password(current, usuario["password_hash"]):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"error": "Contraseña actual incorrecta", "code": "WRONG_PASSWORD"},
        )

    execute(
        "UPDATE app_usuarios SET password_hash = ?, fecha_edicion = GETDATE() WHERE id_usuario = ?",
        (hash_password(new), user["id"]),
    )

    return {"message": "Contraseña actualizada"}
