"""Configuration des workers, lue dans les variables d'environnement."""
from __future__ import annotations

import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parents[1]
MODELS_DIR = Path(os.environ.get("OLIVESMART_MODELS_DIR", BASE_DIR / "models")).resolve()

# Dossier de travail : images téléchargées et observations de chaque job.
STORAGE_DIR = Path(os.environ.get("OLIVESMART_STORAGE_DIR", BASE_DIR / "storage")).resolve()

# Dossiers où le worker accepte de lire des images locales (source LOCAL_ARCHIVE), séparés par ";" sous Windows.
IMAGE_ROOTS = [Path(p).resolve() for p in os.environ.get("OLIVESMART_IMAGE_ROOTS", "").split(os.pathsep) if p.strip()]

THREADS = int(os.environ.get("OLIVESMART_THREADS", "4"))

# Copernicus Data Space (Sentinel Hub Process API) : identifiants OAuth d'un client créé sur le portail CDSE.
COPERNICUS_CLIENT_ID = os.environ.get("COPERNICUS_CLIENT_ID", "")
COPERNICUS_CLIENT_SECRET = os.environ.get("COPERNICUS_CLIENT_SECRET", "")
COPERNICUS_TOKEN_URL = os.environ.get(
    "COPERNICUS_TOKEN_URL",
    "https://identity.dataspace.copernicus.eu/auth/realms/CDSE/protocol/openid-connect/token")
COPERNICUS_PROCESS_URL = os.environ.get("COPERNICUS_PROCESS_URL", "https://sh.dataspace.copernicus.eu/api/v1/process")
