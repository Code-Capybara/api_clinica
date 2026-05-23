from contextlib import asynccontextmanager
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.middleware.cors import CORSMiddleware
from app.config import get_settings
from app.routes.auth import router as auth_router
from app.routes.pacientes import router as pacientes_router
from app.routes.notificaciones import router as notificaciones_router

settings = get_settings()


@asynccontextmanager
async def lifespan(app: FastAPI):
    yield


app = FastAPI(
    title=settings.app_name,
    version=settings.app_version,
    lifespan=lifespan,
    docs_url="/docs",
    redoc_url="/redoc",
)

# ─── CORS ──────────────────────────────────────────────────────────

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["*"],
    max_age=600,
)

# ─── Rate limiting simple (por IP, en memoria) ────────────────────

from collections import defaultdict
import time

request_counts: dict[str, list[float]] = defaultdict(list)

@app.middleware("http")
async def rate_limit_middleware(request: Request, call_next):
    # Solo aplicar a rutas /api
    path = request.url.path
    if path.startswith("/api") or path.startswith("/v1"):
        client_ip = request.client.host if request.client else "unknown"
        now = time.time()
        window = 60  # 1 minuto
        max_requests = 120  # 120 requests por minuto

        requests = [t for t in request_counts[client_ip] if now - t < window]
        request_counts[client_ip] = requests

        if len(requests) >= max_requests:
            return JSONResponse(
                status_code=429,
                content={"error": "Demasiadas solicitudes. Intenta de nuevo en un minuto.", "code": "RATE_LIMIT"},
            )

        request_counts[client_ip].append(now)

    response = await call_next(request)
    return response


# ─── Security headers ─────────────────────────────────────────────

@app.middleware("http")
async def security_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["X-XSS-Protection"] = "1; mode=block"
    response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
    response.headers["Cache-Control"] = "no-store, no-cache, must-revalidate"
    return response


# ─── Routes ───────────────────────────────────────────────────────

app.include_router(auth_router, prefix="/api")
app.include_router(pacientes_router, prefix="/api")
app.include_router(notificaciones_router, prefix="/api")


@app.get("/")
def root():
    return {"app": settings.app_name, "version": settings.app_version, "docs": "/docs"}


@app.get("/health")
def health():
    return {"status": "ok"}
