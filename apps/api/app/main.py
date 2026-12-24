"""FastAPI application. The background worker starts and stops with it."""

import asyncio
import contextlib
import logging

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import get_settings
from app.errors import SafetyMiddleware, install_error_handlers
from app.jobs.queue import worker_loop
from app.ratelimit import limiter
from app.routers import account, ai, aois, health, jobs, keys, timeseries, v1

settings = get_settings()
logging.basicConfig(level=settings.log_level, format="%(asctime)s %(levelname)s %(name)s %(message)s")


@contextlib.asynccontextmanager
async def lifespan(_: FastAPI):
    worker = asyncio.create_task(worker_loop()) if settings.run_worker else None
    yield
    if worker:
        worker.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await worker


app = FastAPI(
    title="GeoPulse API",
    version="1.0.0",
    description=(
        "Satellite indices over time for areas you draw. Customers use the read-only `/v1` routes with an "
        "`X-API-Key` header. The other routes serve the dashboard and need a signed-in user.\n\n"
        "Contains modified Copernicus Sentinel data."
    ),
    lifespan=lifespan,
)
app.state.limiter = limiter
install_error_handlers(app)

app.add_middleware(SafetyMiddleware)
# Added last, so it is outermost and error responses carry CORS headers as well.
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.origins,
    allow_methods=["GET", "POST", "DELETE"],
    allow_headers=["Authorization", "Content-Type", "X-API-Key"],
)

for module in (health, account, aois, timeseries, jobs, keys, ai, v1):
    app.include_router(module.router)
if settings.dev_login:
    app.include_router(account.dev_router)
