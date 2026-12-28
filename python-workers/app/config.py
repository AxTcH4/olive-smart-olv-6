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

# Observabilité (rapport, section J) : mêmes variables que les services Java.
# Traces OTLP/HTTP vers Tempo ; vide = pas d'export (les traces restent locales).
OTEL_TRACES_ENDPOINT = os.environ.get("OTEL_TRACES_ENDPOINT", "")
TRACING_SAMPLING_PROBABILITY = float(os.environ.get("TRACING_SAMPLING_PROBABILITY", "0.1"))
LOG_LEVEL = os.environ.get("OLIVESMART_LOG_LEVEL", "INFO")

# Détection en direct sur la carte satellite (module live). Esri World Imagery : extraction automatique autorisée
# pour un usage non commercial, attribution obligatoire. Zoom 18 : environ 0,5 m/px, l'échelle des modèles satellite.
SAT_TILE_URL = os.environ.get(
    "OLIVESMART_SAT_TILE_URL",
    "https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}")
SAT_ATTRIBUTION = os.environ.get("OLIVESMART_SAT_ATTRIBUTION", "Esri, Maxar, Earthstar Geographics")
SAT_ZOOM = int(os.environ.get("OLIVESMART_SAT_ZOOM", "18"))
SAT_MAX_AREA_HA = float(os.environ.get("OLIVESMART_SAT_MAX_AREA_HA", "100"))

# Rejeu d'un vol de drone réel (photos JPEG avec GPS EXIF), pour la démonstration du mode drone.
DRONE_DEMO_DIR = os.environ.get("OLIVESMART_DRONE_DEMO_DIR", "")
# Métadonnées (date, capteur, précision) de l'image Esri : dernier service World_Imagery_Metadata publié,
# ou un service imposé par OLIVESMART_SAT_METADATA_URL. Vide pour une autre source de tuiles.
SAT_METADATA_ROOT = os.environ.get("OLIVESMART_SAT_METADATA_ROOT",
                                   "https://metadata.maptiles.arcgis.com/arcgis/rest/services")
SAT_METADATA_URL = os.environ.get("OLIVESMART_SAT_METADATA_URL", "")
