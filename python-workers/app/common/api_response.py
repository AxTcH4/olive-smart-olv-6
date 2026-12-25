"""Enveloppe de réponse commune à toute l'équipe (même format que ApiResponse du module api-contract)."""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from fastapi import FastAPI, Request
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse


def _now() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def success(message: str, data: Any = None) -> dict:
    return {"success": True, "message": message, "data": jsonable_encoder(data, by_alias=True),
            "timestamp": _now(), "error": None}


def failure(message: str, code: str, details: Any = None) -> dict:
    return {"success": False, "message": message, "data": None, "timestamp": _now(),
            "error": {"code": code, "details": jsonable_encoder(details)}}


class WorkerError(Exception):
    """Erreur métier ou technique renvoyée au service appelant avec un code stable."""

    def __init__(self, status: int, code: str, message: str, details: Any = None):
        super().__init__(message)
        self.status, self.code, self.message, self.details = status, code, message, details


def register_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(WorkerError)
    async def _worker_error(_: Request, exc: WorkerError):
        return JSONResponse(status_code=exc.status, content=failure(exc.message, exc.code, exc.details))

    @app.exception_handler(RequestValidationError)
    async def _validation_error(_: Request, exc: RequestValidationError):
        details = [{"field": ".".join(str(p) for p in e["loc"][1:]), "message": e["msg"]} for e in exc.errors()]
        return JSONResponse(status_code=400, content=failure("Requête invalide.", "VALIDATION_ERROR", details))

    @app.exception_handler(Exception)
    async def _unexpected(_: Request, exc: Exception):
        return JSONResponse(status_code=500, content=failure("Erreur interne du worker.", "INTERNAL_ERROR"))
