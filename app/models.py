from pydantic import BaseModel, EmailStr
from typing import Optional
from datetime import datetime


# ─── Auth ─────────────────────────────────────────────────────────

class LoginRequest(BaseModel):
    email: str
    password: str


class LoginResponse(BaseModel):
    token: str
    expires_in: int = 86400
    usuario: dict
    pacientes: list[dict]


class RefreshResponse(BaseModel):
    token: str
    expires_in: int = 86400


class RecuperarRequest(BaseModel):
    email: str


class RestablecerRequest(BaseModel):
    token: str
    password: str


class PasswordChangeRequest(BaseModel):
    current_password: str
    new_password: str


class UserUpdateRequest(BaseModel):
    email: str


# ─── Paciente ─────────────────────────────────────────────────────

class PacienteResponse(BaseModel):
    id: int
    folio: Optional[str] = None
    nombre: Optional[str] = None
    apellidos: Optional[str] = None
    genero: Optional[int] = None
    genero_desc: Optional[str] = None
    fecha_nacimiento: Optional[datetime] = None
    lugar_nacimiento: Optional[str] = None
    cc: Optional[str] = None
    grupo_etnico: Optional[str] = None
    estado_civil: Optional[str] = None
    ocupacion: Optional[str] = None
    tipo_sangre: Optional[str] = None
    tipo_paciente: Optional[int] = None
    tipo_paciente_desc: Optional[str] = None
    organizacion_id: Optional[int] = None
    organizacion_nombre: Optional[str] = None
    estado_residencia: Optional[str] = None
    direccion: Optional[str] = None
    foto: Optional[str] = None
    foto_url: Optional[str] = None
    contactos: list[dict] = []


class PacienteUpdateRequest(BaseModel):
    direccion: Optional[str] = None
    estado_residencia: Optional[str] = None
    ocupacion: Optional[str] = None
    cc: Optional[str] = None


# ─── Citas ────────────────────────────────────────────────────────

class CitaResponse(BaseModel):
    id: int
    fecha_inicio: datetime
    fecha_termino: datetime
    motivo: Optional[str] = None
    notas: Optional[str] = None
    videollamada: Optional[str] = None
    color: Optional[str] = None
    id_doctor: Optional[int] = None
    nombre_doctor: Optional[str] = None
    estatus: Optional[str] = None


class PaginatedCitas(BaseModel):
    data: list[dict]
    total: int
    page: int
    per_page: int
    pages: int


# ─── Estudios ─────────────────────────────────────────────────────

class EstudioResponse(BaseModel):
    id: int
    id_paciente: Optional[int] = None
    tipo: Optional[int] = None
    tipo_desc: Optional[str] = None
    fecha: Optional[str] = None
    encargado: Optional[str] = None
    descripcion: Optional[str] = None
    tiene_documento: bool = False
    documento_url: Optional[str] = None


class PaginatedEstudios(BaseModel):
    data: list[dict]
    total: int
    page: int
    per_page: int
    pages: int


# ─── Contactos ────────────────────────────────────────────────────

class ContactoRequest(BaseModel):
    id: Optional[int] = None
    tipo: int = 1
    tipo_telefono: Optional[str] = None
    lada: Optional[str] = None
    telefono: Optional[str] = None
    correo: Optional[str] = None
    nombre: Optional[str] = None
    parentesco: Optional[str] = None
    nota: Optional[str] = None


class ContactosUpdateRequest(BaseModel):
    contactos: list[ContactoRequest]


# ─── Dispositivos / Notificaciones ─────────────────────────────────

class DeviceRequest(BaseModel):
    expo_token: str
    plataforma: Optional[str] = None


class NotificationCreateRequest(BaseModel):
    id_usuario: int
    id_paciente: Optional[int] = None
    tipo: str
    titulo: str
    mensaje: Optional[str] = None
    datos: Optional[str] = None  # JSON string


class NotificationResponse(BaseModel):
    id_notificacion: int
    id_usuario: int
    id_paciente: Optional[int] = None
    tipo: str
    titulo: str
    mensaje: Optional[str] = None
    datos: Optional[str] = None
    leida: bool
    fecha_creacion: datetime


class PaginatedNotifications(BaseModel):
    data: list[dict]
    total: int
    no_leidas: int
    page: int
    per_page: int
    pages: int
