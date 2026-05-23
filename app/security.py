from datetime import datetime, timezone, timedelta
import hashlib
from jose import JWTError, jwt
from passlib.context import CryptContext
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from app.config import get_settings, Settings
from app.database import fetch_one, fetch_all

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")
security = HTTPBearer(auto_error=False)


def hash_password(password: str, settings: Settings | None = None) -> str:
    s = settings or get_settings()
    return hashlib.sha256((password + s.secret_key).encode()).hexdigest()


def verify_password(plain: str, hashed: str, settings: Settings | None = None) -> bool:
    s = settings or get_settings()

    # Compatibilidad con SHA256 (migración desde Flask)
    expected_sha = hashlib.sha256((plain + s.secret_key).encode()).hexdigest()
    if hashed == expected_sha:
        return True

    # Intentar bcrypt (usuario migrado o nuevo)
    try:
        return pwd_context.verify(plain, hashed)
    except (ValueError, TypeError):
        return False


def create_token(usuario_id: int, email: str, settings: Settings | None = None) -> str:
    s = settings or get_settings()
    now = datetime.now(timezone.utc)
    payload = {
        "sub": str(usuario_id),
        "email": email,
        "iat": now,
        "exp": now + timedelta(minutes=s.access_token_expire_minutes),
        "type": "access",
    }
    return jwt.encode(payload, s.secret_key, algorithm=s.algorithm)


def decode_token(token: str, settings: Settings | None = None) -> dict:
    s = settings or get_settings()
    try:
        payload = jwt.decode(token, s.secret_key, algorithms=[s.algorithm])
        if payload.get("type") != "access":
            raise JWTError("Tipo de token inválido")
        return payload
    except JWTError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"error": "Token inválido o expirado", "code": "TOKEN_INVALID"},
        )


async def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(security),
    settings: Settings = Depends(get_settings),
):
    if not credentials:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"error": "Token no proporcionado", "code": "TOKEN_MISSING"},
        )

    payload = decode_token(credentials.credentials, settings)
    usuario_id = int(payload["sub"])

    usuario = fetch_one(
        "SELECT id_usuario, email, nombre, activo FROM app_usuarios WHERE id_usuario = ? AND activo = 1",
        (usuario_id,),
    )

    if not usuario:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"error": "Usuario no encontrado o desactivado", "code": "USER_NOT_FOUND"},
        )

    return {"id": usuario_id, "email": payload["email"], "nombre": usuario["nombre"]}


async def verify_paciente_access(
    id_paciente: int,
    user: dict = Depends(get_current_user),
):
    vinculacion = fetch_one(
        "SELECT 1 FROM app_usuario_pacientes WHERE id_usuario = ? AND id_paciente = ? AND activo = 1",
        (user["id"], id_paciente),
    )

    if not vinculacion:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={"error": "No tienes acceso a este paciente", "code": "PATIENT_NOT_LINKED"},
        )

    return id_paciente


def get_pacientes_vinculados(usuario_id: int) -> list[dict]:
    rows = fetch_all(
        """SELECT p.id_paciente AS id, p.nombre_paciente AS nombre,
                  p.apellidos_paciente AS apellidos, p.folio_paciente AS folio,
                  p.foto_paciente AS foto, up.relacion
           FROM app_usuario_pacientes up
           JOIN pacientes p ON p.id_paciente = up.id_paciente AND p.borrado_logico = 0
           WHERE up.id_usuario = ? AND up.activo = 1
           ORDER BY up.relacion, p.apellidos_paciente""",
        (usuario_id,),
    )
    return rows
