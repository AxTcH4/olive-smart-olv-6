# Python Workers — Image Processing et Change Detection

Composants de calcul d'OliveSmart (rapport sprint 1, section 2.1.2 G). Une seule application FastAPI porte les deux
responsabilités, avec des modules et des endpoints séparés. Ce ne sont **pas** des microservices métier : ils n'ont pas
de base de données et ne prennent aucune décision de risque. Ils sont appelés par `change-analysis-service`.

| Worker | Endpoint | Rôle |
|---|---|---|
| Image Processing | `POST /processing/jobs/{jobId}` | Récupère les images des acquisitions, détecte les couronnes dans la parcelle, renvoie les observations |
| Change Detection | `POST /change-detection/jobs` | Compare chaque arbre suivi entre sa première et la dernière acquisition, renvoie les indicateurs |
| — | `GET /health` | État du service et des modèles chargés |

Port : **8000** (convention de l'équipe, « DL Service »). Toutes les réponses JSON utilisent l'enveloppe commune
`{success, message, data, timestamp, error{code, details}}`.

## Place dans le flux d'une analyse

```
change-analysis-service
   │ 1. POST /processing/jobs/{jobId}      {parcelId, parcelGeometry, acquisitions[]}
   │    ← batches[] : une liste d'observations par acquisition (forme ObservationBatchRequest du rapport)
   │ 2. transmet chaque batch à tree-tracking-service (POST /internal/acquisitions/{id}/observations)
   │ 3. récupère les snapshots (treeId stable) auprès de tree-tracking-service
   │ 4. POST /change-detection/jobs        {jobId, trees[{treeId, snapshots[{acquisitionId, observationId}]}]}
   │    ← indicators[] : changeScore, crownAreaVariation, vegetationVariation par treeId
   ▼ 5. persiste les ChangeIndicators puis les transmet à decline-risk-service
```

Le worker garde les observations de chaque job dans `storage/jobs/{jobId}/processing.json` : l'étape 4 relit les
positions et les images produites à l'étape 1, sans que tree-tracking-service ait à renvoyer les géométries.

## Contrats

### `POST /processing/jobs/{jobId}`

```json
{
  "parcelId": "uuid",
  "parcelGeometry": { "type": "Polygon", "coordinates": [[[16.47, 40.76], "..."]] },
  "acquisitions": [
    { "acquisitionId": "uuid", "acquisitionDate": "2019-06-01", "source": "LOCAL_ARCHIVE",
      "sourceReference": "2019_WV2_RGB.tif", "imageReference": "D:/archive/2019_WV2_RGB.tif" }
  ]
}
```

- `source` : `LOCAL_ARCHIVE` (GeoTIFF dans un dossier autorisé) ou `SENTINEL2` (téléchargé sur Copernicus Data Space
  par la Process API, à la date de l'acquisition).
- Réponse `data` : `{jobId, batches[], warnings[]}`. Chaque batch reprend `acquisitionId`, `acquisitionDate`, `source`,
  `sourceReference`, `imageReference`, `detector` et `observations[]` :
  `{observationId, centroid{x, y, crs}, crownGeometry (Polygon GeoJSON), crownArea (m²), vegetationIndices{exgMean}}`.
- Coordonnées en **WGS 84 (EPSG:4326)**, comme les parcelles. Le rapport laisse le CRS « à fixer dans le contrat
  d'intégration du worker » : ce choix est à valider avec tree-tracking-service.

### `POST /change-detection/jobs`

```json
{ "jobId": "uuid",
  "trees": [ { "treeId": "uuid", "snapshots": [ { "acquisitionId": "uuid", "observationId": "uuid" } ] } ] }
```

Réponse `data` : `{jobId, modelVersion, threshold, indicators[], skipped[], comparisons[], warnings[]}`.

| Champ d'un indicateur | Signification |
|---|---|
| `changeScore` | Score du Siamese v2 (0-1) : disparition apparente de la couronne entre les deux dates |
| `crownAreaVariation` | (surface finale − surface initiale) / surface initiale ; **−1** si la couronne n'est plus détectée |
| `vegetationVariation` | Écart de l'indice de verdure RGB (ExG) dans un disque de 2 m. **Ce n'est pas un NDVI** (pas de proche infrarouge) |
| `qualityStatus` | Décision des garde-fous : `NO_ALERT`, `ALERT_TO_VERIFY`, `STRONG_ALERT`, `DOUBTFUL_REGISTRATION`, `ATYPICAL_BLOCK`, `IMAGE_UNUSABLE`, `BATCH_SUSPENDED` |
| `reliable` | `true` si aucun garde-fou ne bloque la décision |

Le worker ne classe pas les arbres en niveaux de risque : c'est le rôle de `decline-risk-service` (RiskRuleEngine).

### Codes d'erreur

| HTTP | Code | Cas |
|---|---|---|
| 400 | `VALIDATION_ERROR`, `IMAGE_REFERENCE_MISSING` | Requête mal formée |
| 403 | `IMAGE_PATH_FORBIDDEN` | Image hors des dossiers autorisés |
| 404 | `IMAGE_NOT_FOUND` | Fichier absent |
| 409 | `PROCESSING_NOT_DONE` | Change Detection appelé avant Image Processing pour ce job |
| 422 | `INCOMPATIBLE_RESOLUTION`, `INCOMPATIBLE_BANDS`, `INCOMPATIBLE_RADIOMETRY`, `IMAGE_NOT_GEOREFERENCED`, `PARCEL_OUTSIDE_IMAGE`, `TREES_OUTSIDE_IMAGE` | Image inutilisable par les modèles |
| 502 / 503 | `COPERNICUS_UNAVAILABLE`, `COPERNICUS_CREDENTIALS_MISSING`, `MODEL_UNAVAILABLE` | Dépendance indisponible |

## Modèles (`models/`)

| Fichier | Modèle | Domaine validé | Performances |
|---|---|---|---|
| `siamese_v2_seed0..4.onnx` + `siamese_v2.json` | Siamese CNN v2, ensemble de 5 graines | WorldView-2 RGB 8 bits, 0,5 m (OQDS, Pouilles) | Scores identiques à l'étude DL sur le Test OQDS (écart max 1,5e-7) |
| `couronnes_yolo11n.onnx` + `couronnes_yolo11n.json` | YOLO11n, détection de couronnes | Images drone ≈ 1,7 cm/px | Test OliveTreeCrownsDb : F1 0,82, mAP50 0,84 |
| — (`opencv_crowns.py`) | Méthode OpenCV (différence de gaussiennes) | Satellite 0,3-0,7 m | Test OQDS : précision 0,45, rappel 0,53, F1 0,48 |

`siamese_v2.json` contient la normalisation, le seuil (0,7185, F1 maximal en Validation) et les garde-fous G1-G5,
exportés du checkpoint d'entraînement : le worker n'a pas besoin de PyTorch. Chaque fichier ONNX est vérifié par son
empreinte SHA-256 au démarrage. Le détecteur est choisi selon la résolution de l'image :

| Résolution | Détection des couronnes | Change Detection |
|---|---|---|
| ≤ 5 cm/px (drone) | YOLO11n (plage utilisable 1,3-2,3 cm/px) | non disponible : le Siamese est entraîné à 0,5 m |
| 0,3-0,7 m (satellite très haute résolution) | OpenCV | Siamese v2 |
| autre, dont **Sentinel-2 (10 m)** | refus `INCOMPATIBLE_RESOLUTION` | — |

**Limite connue :** à 10 m par pixel, une couronne d'olivier (3 à 6 m) occupe moins d'un pixel. Sentinel-2 ne permet
donc pas de suivre les arbres un par un ; le worker le refuse explicitement au lieu de produire des résultats faux.
Le téléchargement Sentinel-2 est en place pour le jour où une source plus fine sera branchée sur le même contrat.

## Observabilité (rapport, section J)

Les workers suivent le même plan que les services Java (stack Grafana).

- **Traces** : OpenTelemetry (instrumentation FastAPI et httpx), `service.name=python-workers`, export OTLP/HTTP
  vers Tempo. FastAPI reprend l'en-tête `traceparent` envoyé par change-analysis-service : les traitements
  apparaissent dans la trace de l'analyse, avec un span `image-processing job` ou `change-detection job`.
  Sans `OTEL_TRACES_ENDPOINT`, rien n'est exporté.
- **Métriques** : `GET /metrics` au format Prometheus. Ce chemin n'est pas routé par la gateway.
  - `olivesmart_worker_http_requests_total{method, route, status}` et `olivesmart_worker_http_request_duration_seconds` ;
  - `olivesmart_worker_job_duration_seconds{worker, outcome}` : durée d'un traitement complet.
  Les étiquettes utilisent le modèle de route (`/processing/jobs/{job_id}`), jamais l'identifiant du job.
- **Logs** : sortie standard, au format `[python-workers,trace_id,span_id]`. Alloy les collecte vers Loki.

## Lancer

```bash
cd python-workers
uv venv --python 3.12 .venv          # ou : python -m venv .venv
uv pip install -r requirements.txt   # ou : .venv/Scripts/pip install -r requirements.txt
set OLIVESMART_IMAGE_ROOTS=D:\archive_images
.venv/Scripts/uvicorn app.main:app --port 8000
```

| Variable | Défaut | Rôle |
|---|---|---|
| `OLIVESMART_IMAGE_ROOTS` | (vide) | Dossiers lisibles pour `LOCAL_ARCHIVE`, séparés par `;` sous Windows |
| `OLIVESMART_STORAGE_DIR` | `python-workers/storage` | Images téléchargées et observations par job (non versionné) |
| `OLIVESMART_THREADS` | `4` | Threads ONNX Runtime |
| `COPERNICUS_CLIENT_ID`, `COPERNICUS_CLIENT_SECRET` | (vide) | Client OAuth du Copernicus Data Space, pour `SENTINEL2` |
| `OTEL_TRACES_ENDPOINT` | (vide) | Export des traces, par ex. `http://localhost:4318/v1/traces` (Tempo) |
| `TRACING_SAMPLING_PROBABILITY` | `0.1` | Part des traces gardées ; une trace déjà échantillonnée en amont reste gardée |
| `OLIVESMART_LOG_LEVEL` | `INFO` | Niveau des logs `olivesmart` |

Documentation interactive : `http://localhost:8000/docs`.

## Tests

```bash
uv sync                                  # ou : uv pip install -r requirements.txt, ou : pip install -e ".[test]"
.venv/Scripts/python -m pytest -q        # le python du venv, pas celui du système
```

Les trois installations ajoutent pytest. `pip install .` (sans `[test]`) ne l'installe pas.

- `tests/test_api.py` : flux complet sur des images synthétiques, refus d'une image à 10 m, chemin interdit, requête
  invalide, ordre des appels.
- `tests/test_telemetry.py` : `/metrics` au format Prometheus, trace de change-analysis-service reprise
  (`traceparent`).
- `tests/test_siamese_reference.py` : vérifie que les scores du worker sont ceux de l'étude sur le Test OQDS. Il
  demande les données OQDS (non versionnées) : `OQDS_DIR` doit contenir `raster_data/2019_WV2_RGB.tif`,
  `raster_data/2021_WV2_RGB.tif`, `oqds_features_splits.csv` et `test_predictions.csv`.

## Structure

```
app/
├── main.py                  application FastAPI, chargement des modèles, /health
├── config.py                variables d'environnement
├── common/                  enveloppe ApiResponse, DTO communs, lecture des GeoTIFF, stockage par job,
│                            telemetry.py (traces, /metrics, logs)
├── image_processing/        imagery.py (archive locale, Copernicus), opencv_crowns.py, yolo_crowns.py, service, router
└── change_detection/        siamese.py (modèle et garde-fous), service, router
models/                      ONNX et fiches JSON
tests/
```
