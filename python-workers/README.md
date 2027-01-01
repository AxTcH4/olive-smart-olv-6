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

### Détection en direct (`/live/**`, via la Gateway `/api/live/**`)

Réponses en flux NDJSON (une ligne JSON par événement) : la carte se remplit pendant le calcul.

| Route | Entrée | Événements ou réponse |
|---|---|---|
| `POST /live/parcel-detection` | `{"geometry": Polygon GeoJSON}` dessiné sur la carte | `start`, `imagery`, `trees` (par bloc de 250 m), `done`, `metadata`, `error` |
| `POST /live/drone/flights` | — | `{flightId}` : les images suivantes sont fusionnées dans ce vol |
| `POST /live/drone/frames?flightId&lat&lon&heightM&yawDeg&gsdCm` | octets JPEG/PNG (photo de drone ou image d'une vidéo) | couronnes, emprise au sol, arbres du vol |
| `POST /live/drone/videos` | — | `{videoId}` : vidéo sans GPS, chaque arbre n'est compté qu'une fois |
| `POST /live/drone/videos/{videoId}/frames` | octets JPEG/PNG (image de la vidéo) | couronnes de l'image, `uniqueTrees`, état du recalage |
| `POST /live/drone/demo` | `{"maxFrames"?}` | rejoue un vol réel enregistré (`OLIVESMART_DRONE_DEMO_DIR`) : `start`, `frame`, `skipped`, `done` |
| `GET /live/imagery-versions?lat&lon` | point WGS 84 | versions de la carte satellite (Esri Wayback) où l'image change en ce point, avec date de prise de vue et capteur |
| `POST /live/parcel-comparison` | `{"geometry", "versions"?: [n1, n2], "dates"?: [d1, d2], "mode"?: "defaut" \| "large"}` | compare deux dates : `start`, `imagery`, `trees`, `alignment`, `done` (arbres disparus et à vérifier), `error`. `"large"` (v7, facultatif) cherche plus de disparus : test neuf Pouilles rappel 0,74 / précision 0,71 (v4 0,32 / 0,74) ; Meknès précision 0,96, 0,34 fausse alerte pour 100 arbres |

- **Image satellite** : tuiles Esri World Imagery au zoom 18 (environ 0,5 m/px), mises en cache sur disque. Ce n'est
  pas une image du jour : `imagery.metadata` (ou l'événement `metadata`, si le service d'Esri répond plus tard)
  donne la date de prise de vue, le capteur et la précision de position annoncés par Esri.
- **Arbres** : détecteur YOLO11n satellite (`couronnes_sat_yolo11n.onnx`) s'il est présent, méthode OpenCV sinon.
  Avec OpenCV seulement, une détection sans végétation (indice ExG sous le seuil d'Otsu de la parcelle) est écartée ;
  avec YOLO ce filtre n'est pas appliqué (les oliviers gris-vert de l'imagerie Esri tombent souvent sous le seuil).
  Les détections YOLO faibles (score entre 0,03 et le seuil du modèle) ne sont pas des arbres, mais empêchent de
  signaler un emplacement vide tout près (0,3 fois l'écartement entre arbres). La parcelle est traitée par blocs de
  512 px ; un arbre sur la frontière de deux blocs est compté une fois.
- **États**, relatifs aux autres arbres de la même parcelle (au moins 10 arbres) : `VIGOROUS`, `WATCH` (couronne plus
  petite de 25 % que la médiane, ou nettement moins verte), `WEAK` (plus petite de 50 %, ou très peu verte). Ce sont
  des indices visibles pour prioriser une inspection, pas un diagnostic de maladie.
- **Emplacements vides** (`MISSING`, avec `confidence`) : nœud d'une grille de plantation estimée localement (cases de
  40 m), encadré par des arbres sur la même rangée et sur les rangées voisines, loin du bord, avec un aspect de sol nu,
  et sans arbre détecté à moins d'une demi-maille (un arbre aussi proche est l'arbre du nœud, dont le centre détecté
  est décalé). Mesure hors Meknès (OQDS, Pouilles, vérité par NDVI WorldView-2 2021, détecteur actuel) : Val 68
  signalés, 89,7 % de sol nu ; Test (deuxième lecture, faite une fois après les choix sur Val) 53 signalés, 98,1 % de
  sol nu. Le rappel reste très faible : 4 arbres arrachés retrouvés sur 48 en rangée, 1 sur 16 isolés (Test), 0 sur 13
  et 0 sur 3 (Val). Les vergers OQDS ne sont presque pas plantés en grille (régularité médiane des arbres OQDS
  eux-mêmes : 0,19) ; la règle s'y abstient, et aucune variante essayée sur Val ne fait mieux qu'un cas de plus.
  Meknès (grille régulière, référence drone de 2021) : 3 emplacements signalés, trop peu pour conclure.
- **Drone** : pose lue dans l'EXIF/XMP DJI (GPS, hauteur, cap, caméra) ; image remise à 1,7 cm/px ; chaque image est
  recalée sur les arbres déjà vus (similitude : translation, petite rotation et échelle ; l'échelle commune au vol corrige
  l'erreur de hauteur du drone) puis fusionnée un pour un ; un arbre doit être revu sur au moins un tiers des images qui
  le couvrent. Une couronne coupée par le bord de l'image n'est pas évaluée (`UNKNOWN`) tant qu'elle n'est pas vue entière.
- **Deux dates** : versions d'archive de la même carte (Esri Wayback). Les deux images sont recalées (corrélation puis
  paires d'arbres) ; un arbre vu à la date ancienne est « disparu » seulement sans détection proche, avec un aspect de sol
  à la date récente et des voisins toujours présents ; sinon « à vérifier ». Sans YOLO, ou si le recalage est ambigu,
  tout passe en « à vérifier ». Le détecteur voit moins d'arbres sur les images anciennes ou d'hiver : beaucoup de
  disparitions réelles peuvent être manquées.
  **Siamese Esri** : si `siamese_esri` est chargé (et YOLO), c'est lui qui juge chaque arbre ancien non retrouvé
  (`summary.decision` = `siamese`, `changeThreshold` = 0,4147 ; `changeProbability` par arbre) : probabilité >= 0,4147
  disparu, entre 0,2112 et 0,4147 à vérifier, dessous présent ; sans lui, ou si le recalage est ambigu, les règles
  ci-dessus (`decision` = `rules`, `changeProbability` = `null`). Version 2 (patch de 48 px, soit 24 m) : entraîné sur
  OQDS train seulement, sur des paires 2019 / 2021 recalées arbre par arbre (dans les rasters OQDS, l'image 2021 est
  décalée de 6 m en médiane aux mêmes coordonnées), étiquettes d'entraînement nettoyées au NDVI, avec une augmentation
  qui simule le rendu des tuiles Esri (assombrissement, contraste, couleur différente à chaque date, flou, JPEG) et un
  sol herbeux ou sec, et une normalisation par patch. Mesure sur les tuiles Wayback 26/10/2018 -> 07/08/2021 des
  Pouilles, vérité OQDS recalée (réglage sur les blocs val, blocs test lus une fois par version) :

  | Blocs test Wayback | Siamese v2 | Siamese Esri version 1 (32 px) | Siamese Esri version 2 (actuel) |
  |---|---|---|---|
  | Modèle seul, 141 arrachés / 2 870 présents : reconnus / alertes sur présents | 0 / 0 | 49 / 46 | 42 / 35 |
  | Avec la bande « à vérifier » : reconnus / alertes sur présents | — | 75 / 124 | 83 / 130 |
  | PR-AUC / ROC-AUC | 0,395 / 0,886 | 0,375 / 0,913 | 0,403 / 0,932 |
  | Chaîne complète : disparus vrais / faux, alertes sur présents (règles : 1 / 2, 18) | 0 / 0, 0 | 3 / 2, 3 | non remesurée |
  | « À vérifier » sans vérité OQDS (règles : 142) | 0 | 30 | non remesurée |

  Sur les blocs val, à fausses alertes égales, la version 2 reconnaît plus d'arrachés (60 contre 55 sur 123 pour
  32 alertes sur 2 975 présents ; 70 contre 64 pour 89 alertes) ; au seuil, 55 arrachés pour 17 alertes (version 1 :
  55 pour 32). Sur le test, son classement est un peu meilleur (PR-AUC 0,403 contre 0,375) mais, au seuil, elle
  reconnaît moins d'arrachés (42 contre 49) pour moins d'alertes (35 contre 46).
  Plafond : une partie des arbres « arrachés » d'OQDS ne l'est pas visiblement sur l'image Wayback 2021. Lecture à
  l'oeil (`Project-JEE_DL/outputs/siamese_robuste/plafond/`) : couronne disparue ou réduite à une souche ou un arbre
  sec dans 68 cas sur 123 en val et 93 sur 141 en test (lecture du test faite avant ses scores) ; 37 et 30 arbres sont
  encore visibles en couronne, les autres incertains ou sans couronne au point dès 2018. Sur ces 93 arbres visiblement
  disparus du test, la version 2 en reconnaît 36 au seuil et 67 avec la bande « à vérifier » (version 1 : 41 et 62).
  La chaîne reste limitée par la détection : YOLO ne voit à la date ancienne que 15 des 141 arbres arrachés du test.
  Le Siamese v2 (`compare.SIAMESE_DECISION`, désactivé) n'est pas utilisé ici : sur les tuiles Esri ses probabilités
  sont écrasées (médiane 0,013 pour les arbres arrachés du test), il classe pourtant presque aussi bien (PR-AUC 0,395).

### Codes d'erreur

| HTTP | Code | Cas |
|---|---|---|
| 400 | `VALIDATION_ERROR`, `IMAGE_REFERENCE_MISSING` | Requête mal formée |
| 403 | `IMAGE_PATH_FORBIDDEN` | Image hors des dossiers autorisés |
| 404 | `IMAGE_NOT_FOUND` | Fichier absent |
| 409 | `PROCESSING_NOT_DONE` | Change Detection appelé avant Image Processing pour ce job |
| 422 | `INCOMPATIBLE_RESOLUTION`, `INCOMPATIBLE_BANDS`, `INCOMPATIBLE_RADIOMETRY`, `IMAGE_NOT_GEOREFERENCED`, `PARCEL_OUTSIDE_IMAGE`, `TREES_OUTSIDE_IMAGE` | Image inutilisable par les modèles |
| (flux, HTTP 200) | `INVALID_GEOMETRY`, `PARCEL_TOO_LARGE`, `SATELLITE_NO_DATA`, `SATELLITE_UNAVAILABLE`, `LIVE_DETECTION_FAILED` ; comparaison : `NOT_ENOUGH_VERSIONS`, `SAME_IMAGERY`, `UNKNOWN_VERSION`, `WAYBACK_UNAVAILABLE`, `LIVE_COMPARISON_FAILED` ; démo drone : `REPLAY_FAILED` | Détection en direct : le flux est déjà ouvert, l'erreur arrive comme dernier événement `{"type": "error", "code", "message"}` (parcelle invalide ou hors limites, plus de 100 ha ou plus de 400 tuiles, pas d'image détaillée, fond satellite injoignable, erreur interne) |
| 404 (direct) | `FLIGHT_NOT_FOUND` | Vol inconnu ou expiré (1 h) |
| 413 / 429 (direct) | `IMAGE_TOO_LARGE`, `TOO_MANY_FLIGHTS` | Image de plus de 40 Mo ; trop de vols actifs en même temps |
| 502 / 503 | `COPERNICUS_UNAVAILABLE`, `COPERNICUS_CREDENTIALS_MISSING`, `MODEL_UNAVAILABLE`, `SATELLITE_UNAVAILABLE`, `DEMO_FLIGHT_UNAVAILABLE` | Dépendance indisponible |

## Modèles (`models/`)

| Fichier | Modèle | Domaine validé | Performances |
|---|---|---|---|
| `siamese_v2_seed0..4.onnx` + `siamese_v2.json` | Siamese CNN v2, ensemble de 5 graines | WorldView-2 RGB 8 bits, 0,5 m (OQDS, Pouilles) | Scores identiques à l'étude DL sur le Test OQDS (écart max 1,5e-7) |
| `siamese_esri_seed0..4.onnx` + `siamese_esri.json` | Siamese CNN (architecture v2, patch de 48 px) entraîné pour le rendu Esri sur des paires OQDS recalées, ensemble de 5 graines ; comparaison de dates en direct | Tuiles Esri Wayback 0,5 m (Pouilles, vérité OQDS) | Blocs test Wayback : PR-AUC 0,403, ROC-AUC 0,932, 42 arrachés sur 141 au seuil (35 alertes sur 2 870) ; version 1 (copie dans `Project-JEE_DL/outputs/siamese_robuste/ancien/`) : 0,375, 0,913, 49 (46 alertes) |
| `couronnes_yolo11n.onnx` + `couronnes_yolo11n.json` | YOLO11n, détection de couronnes | Images drone ≈ 1,7 cm/px | Test OliveTreeCrownsDb : F1 0,82, mAP50 0,84 |
| `couronnes_drone_v4.onnx` + `couronnes_drone_v4.json` | YOLO11n drone v4, deux classes (olivier / autre arbre, seuls les oliviers sont rendus), échelle automatique ; `couronnes_drone_v2` en repli, puis v1 | Images drone, résolution connue ou non | Meknès F1 0,969 (v2 0,960) ; champs grecs tenus à l'écart P 0,84 / R 0,94 (v2 0,90 / 0,85) ; nouveaux sites (Achaïe, Turquie) P 0,38 / R 0,41 (v2 0,21 / 0,18) : pas fiable sur des oliveraies d'un type jamais vu |
| `couronnes_drone_v2.onnx` + `couronnes_drone_v2.json` | YOLO11n drone v2 (repli) | idem | Oliveraies étrangères du test v2 : P 0,88 / R 0,68 |
| — (`opencv_crowns.py`) | Méthode OpenCV (différence de gaussiennes) | Satellite 0,3-0,7 m | Test OQDS : précision 0,45, rappel 0,53, F1 0,48 |
| `couronnes_sat_yolo11n.onnx` + `couronnes_sat_yolo11n.json` | YOLO11n satellite (détection en direct) | Satellite ≈ 0,5 m (tuiles Esri zoom 18) | Test, F1 moyen de 4 jeux : 0,64 (OpenCV 0,21). Meknès, jamais vu : F1 local 0,70, précision 0,89, rappel 0,57 (OpenCV 0,56) |

Le détecteur satellite est entraîné sur des jeux publics où **tous** les arbres sont étiquetés (OAM-TCD, Bengaluru
WorldView-3, arbres hyperarides, CC BY 4.0) et sur OQDS 2019, ramenés à 0,5 m/px. OQDS seul ne suffit pas : ses points
ne couvrent qu'environ la moitié des couronnes visibles, et ceux de 2020-2021 ne tombent plus sur les couronnes.
Le modèle, son seuil (0,12) et le recouvrement de la NMS (0,2) sont choisis sur la Validation ; YOLO11s (+0,008 de F1,
3,7 fois plus lent sur CPU) et l'ajout d'AgroForestree (moins bon) ont été essayés et écartés ; le verger de Meknès, absent de l'entraînement, sert de test
indépendant avec les arbres du vol drone comme référence (`couronnes_sat_yolo11n.json`, `test_independant_meknes`).
Réglage v2 (mêmes poids, `reglage_v2` dans la fiche) : l'image est agrandie à une échelle d'entrée de 0,30 m et le seuil
passe à 0,08, choisis sur les blocs Wayback val des Pouilles. À précision d'inventaire égale, le rappel des oliviers OQDS
sur l'image GeoEye 2018 passe de 0,12 à 0,32 (arrachés : 0,08 à 0,28). Test tenu à l'écart (registre Xylella, lu une fois) :
rappel 0,62 -> 0,66, mais précision lue à l'oeil 0,89 -> 0,84 (écart incertain) ; Meknès F1 local 0,687 -> 0,696.

`siamese_v2.json` contient la normalisation, le seuil (0,7185, F1 maximal en Validation) et les garde-fous G1-G5,
exportés du checkpoint d'entraînement : le worker n'a pas besoin de PyTorch. `siamese_esri.json` a la même forme ; sa
normalisation par patch est dans le graphe ONNX (moyenne 0, écart-type 1 dans la carte), sa taille de patch (`patch_px` = 48),
son seuil (0,4147) et le bas de sa bande « à vérifier » (0,2112) sont fixés sur les blocs val Wayback, ses autres garde-fous sont ceux du v2. Chaque fichier ONNX est vérifié par son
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
| `OLIVESMART_SAT_TILE_URL` | Esri World Imagery | Modèle d'URL des tuiles satellite (`{z}/{y}/{x}`) |
| `OLIVESMART_DRONE_DEMO_DIR` | (vide) | Dossier de photos DJI rejouées par `/live/drone/demo` |

Documentation interactive : `http://localhost:8000/docs`.

## Tests

```bash
uv sync                                  # ou : uv pip install -r requirements.txt, ou : pip install -e ".[test]"
.venv/Scripts/python -m pytest -q        # le python du venv, pas celui du système
```

Les trois installations ajoutent pytest. `pip install .` (sans `[test]`) ne l'installe pas.

- `tests/test_api.py` : flux complet sur des images synthétiques, refus d'une image à 10 m, chemin interdit, requête
  invalide, ordre des appels.
- `tests/test_live.py` : détection en direct sans réseau (tuiles simulées) : conversions Web Mercator, projection
  d'une photo de drone, états, grille de plantation et emplacements vides, flux d'une parcelle, lecture EXIF, fusion
  et recalage d'un vol, routes `/live/**`.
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
├── change_detection/        siamese.py (modèle et garde-fous), service, router
└── live/                    détection en direct : geo.py, tiles.py, parcel.py, tree_state.py, sat_yolo.py,
                             drone.py, replay.py, router.py
models/                      ONNX et fiches JSON
tests/
```
