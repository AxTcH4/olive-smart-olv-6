# Python Workers (Image Processing + Change Detection)

## 1. Purpose
Exécuter les traitements d'image et les modèles de Deep Learning pour les services Spring Boot.
Les workers ne portent aucune logique métier (pas de job, pas de risque, pas de base de données) : ils reçoivent
des images et des références, et renvoient des observations ou des indicateurs.

- **Image Processing Worker** : détecte les couronnes d'oliviers sur chaque image et produit des observations
  (centroïde, polygone de couronne, surface, indice de verdure).
- **Change Detection Worker** : compare chaque arbre suivi entre deux dates avec le réseau siamois et calcule
  ses indicateurs de changement.

## 2. Fundamental Concepts
- **GSD (Ground Sample Distance)** : taille d'un pixel au sol. Une couronne d'olivier mesure 3 à 6 m ; il faut des
  pixels d'au plus 0,5 m pour la voir. Sentinel-2 (10 m) ne suffit pas.
- **Raster géoréférencé** : GeoTIFF dont chaque pixel a une position (CRS + transformation affine).
- **Détection par DoG (Difference of Gaussians)** : une couronne est une tache sombre et ronde ; la différence de deux
  flous gaussiens fait ressortir ces taches.
- **Réseau siamois** : deux images du même arbre passent dans le même CNN ; le modèle sort un score de changement entre 0 et 1.
- **ExG (Excess Green)** : `2G - R - B` normalisé, indice de verdure calculable en RGB (pas de proche infrarouge, donc pas de NDVI).
- **ONNX** : format standard d'un modèle entraîné, exécuté par onnxruntime sans PyTorch.

## 3. Technologies
| Technologie | Pourquoi |
|---|---|
| FastAPI + uvicorn | API HTTP légère, validation des entrées par Pydantic |
| rasterio, shapely | Lecture des GeoTIFF, géométries, changements de CRS |
| OpenCV | Détection des couronnes sur orthophoto 0,5 m |
| onnxruntime | Exécution du Siamese v2 (5 modèles) et de YOLO11n sans PyTorch |
| httpx | Téléchargement Sentinel Hub (Copernicus) |
| pytest | Tests sur images synthétiques et sur le jeu OQDS |

## 4. Architecture
```
app/
  main.py                 application FastAPI, chargement des modèles au démarrage, /health
  config.py               variables d'environnement
  common/                 enveloppe ApiResponse, erreurs, schémas, outils raster, stockage par job
  image_processing/       router, service, détecteurs (opencv_crowns, yolo_crowns), imagery (images)
  change_detection/       router, service, siamese (port fidèle de l'analyseur de l'étude)
models/                   ONNX + fiches JSON (seuils, normalisation, sha256)
tests/
```
Les réponses suivent la même enveloppe que `api-contract` : `{success, message, data, timestamp, error{code, details}}`.

## 5. Workflow
1. change-analysis-service appelle `POST /processing/jobs/{jobId}` avec la parcelle et ses acquisitions.
2. Pour chaque acquisition : lecture de l'image, choix du détecteur selon le GSD (≤ 5 cm : YOLO ; 0,3–0,7 m : OpenCV ;
   sinon refus `INCOMPATIBLE_RESOLUTION`), détection, conservation des couronnes dans la parcelle.
3. Le worker renvoie un lot d'observations par acquisition et garde les références dans `storage/jobs/{jobId}`.
4. change-analysis-service transmet les lots à tree-tracking-service, puis appelle `POST /change-detection/jobs`
   avec les snapshots de chaque arbre.
5. Le Change Detection Worker compare la première et la dernière acquisition de chaque arbre et applique les garde-fous
   G1 à G5 (image noire, écart de luminosité, bande d'incertitude, taux d'alerte du lot, décalage géométrique).

## 6. Inputs and Outputs
| Endpoint | Entrée | Sortie |
|---|---|---|
| `POST /processing/jobs/{jobId}` | `parcelId`, `parcelGeometry` (GeoJSON), `acquisitions[]` | `batches[]` (ObservationBatchRequest du rapport), `warnings` |
| `POST /change-detection/jobs` | `jobId`, `trees[{treeId, snapshots[]}]` | `indicators[{treeId, changeScore, crownAreaVariation, vegetationVariation, qualityStatus, reliable}]`, `skipped`, `comparisons` |
| `GET /health` | | état des modèles |

## 7. Implementation
- Le port du Siamese reproduit les scores de l'étude sur le Test OQDS (écart maximal 1,5e-7 sur 10 199 arbres).
- Détecteur OpenCV mesuré une fois sur le Test OQDS : précision 0,45, rappel 0,53, F1 0,48.
- Les fichiers ONNX sont vérifiés par sha256 au chargement.
- Les chemins d'images locales doivent être dans `OLIVESMART_IMAGE_ROOTS` (sinon `IMAGE_PATH_FORBIDDEN`).

## 8. Technical Decisions
- **Workers sans logique métier** : le rapport les décrit comme des composants techniques, pas des microservices métier.
- **ONNX plutôt que PyTorch** : installation plus légère, résultats identiques.
- **Refus explicite de Sentinel-2** : produire des « couronnes » à 10 m donnerait de faux résultats ; le job échoue avec
  un code clair.
- **Garde-fous non fiables gardés dans la sortie** (`reliable = false`) : traçabilité, sans classer l'arbre.

## 9. Limitations
- Le détecteur OpenCV reste moyen (F1 0,48) : des arbres sont manqués ou fusionnés.
- `vegetationVariation` est un ExG RGB, moins fiable qu'un NDVI.
- Le garde-fou G4 suspend une parcelle dont le taux d'alerte sort de la plage calibrée (par exemple une parcelle très
  touchée) : une inspection humaine est alors nécessaire.
- YOLO11n est sous licence AGPL.

## 10. Defense Questions
- *Pourquoi ne pas utiliser Sentinel-2 ?* 10 m par pixel contre 3 à 6 m de couronne : un arbre tient dans un pixel.
- *Comment savez-vous que le worker reproduit le modèle de l'étude ?* Test automatique contre les prédictions de l'étude (écart < 1e-6).
- *Le score est-il une probabilité de mort ?* Non : un score de changement entre deux images, calibré par un seuil.
- *Pourquoi FastAPI et pas Spring pour l'IA ?* L'écosystème image/ML est en Python ; Spring garde la logique métier.
