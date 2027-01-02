# OliveSmart

Suivi des oliviers arbre par arbre à partir d'images aériennes, pour savoir lesquels inspecter en priorité sur le terrain.
Projet OLV-6, EMSI Marrakech.

![Détection en direct sur une parcelle près de Meknès : 884 oliviers détectés en 2,3 s](screenshots/app-direct-satellite.jpg)

On dessine une parcelle sur la carte satellite. Les oliviers sont détectés en quelques secondes et chacun reçoit un état
visuel (vigoureux, à surveiller, clairsemé). Sur deux dates, l'application liste les arbres disparus ou à vérifier. La
parcelle est ensuite enregistrée, suivie par des analyses temporelles, et les arbres prioritaires partent en mission
d'inspection. Ces états sont des priorités d'inspection, pas un diagnostic : l'inspecteur confirme sur place.

- [Démarrage rapide](#démarrage-rapide)
- [Ce que fait l'application](#ce-que-fait-lapplication)
- [Architecture](#architecture)
- [Installation complète](#installation-complète)
- [API](#api)
- [Tests et intégration continue](#tests-et-intégration-continue)
- [Résultats et limites](#résultats-et-limites)
- [Reproduire les modèles](#reproduire-les-modèles)
- [Données et crédits](#données-et-crédits)
- [Équipe](#équipe)
- [Licence](#licence)

## Démarrage rapide

Pour voir l'interface sans rien installer d'autre que Node.js 20+ (données de démonstration, aucun service lancé) :

```bash
git clone https://github.com/AxTcH4/olive-smart-olv-6
cd olive-smart-olv-6/frontend/olivesmart-client
npm install
npm run dev:mock
```

Ouvrir `http://localhost:3000`. Pour la plateforme complète (services Java, MySQL, workers Python), voir
[Installation complète](#installation-complète).

## Ce que fait l'application

| Écran | Rôle |
|---|---|
| Vue d'ensemble | Parcelles, surface suivie, analyses lancées, arbres à inspecter, scores mesurés des modèles |
| Mes parcelles | Liste des parcelles ; chaque parcelle a sa carte, ses arbres suivis, ses analyses et ses arbres à inspecter |
| Détection en direct | Carte satellite (parcelle dessinée), photos ou vidéo de drone, comparaison de deux dates |
| Analyses temporelles | Comparaison d'une parcelle entre deux dates d'image, arbre par arbre |
| Suivi des arbres, Niveau de risque | Historique des couronnes et niveau de risque de chaque arbre |
| Arbres à inspecter, Missions | Arbres prioritaires, missions d'inspection et observations de terrain |
| Données de référence | Inspections confirmées, qui servent de référence |

La recherche de lieu accepte un nom (douar, commune), des coordonnées décimales ou en degrés-minutes-secondes, et un lien
Google Maps.

| Espace d'une parcelle | Comparaison de deux dates |
|---|---|
| ![Espace parcelle : synthèse, carte des arbres colorés par niveau de risque](screenshots/app-espace-parcelle.jpg) | ![Deux dates, avril 2023 et juin 2025 : 1 arbre disparu, 3 à vérifier](screenshots/app-deux-dates.jpg) |

### Démonstration

Parcours complet (2 min 43) : recherche d'un lieu, parcelle dessinée et détectée, comparaison de deux dates, photos de
drone, parcelle enregistrée, analyse temporelle, niveaux de risque et arbres à inspecter.

https://github.com/user-attachments/assets/7f19f536-556e-4580-9ef1-07c7af8c191e

Première démonstration (import d'une image de drone, analyses, missions) :

https://github.com/user-attachments/assets/a9f1f3fa-bc45-4305-9c32-6b99b116fae4

## Architecture

![Architecture d'OliveSmart](screenshots/architecture.png)

Flèches pleines : appels REST. Flèches fines : appels OpenFeign signés par un jeton de service. Enveloppes : événements RabbitMQ.

| Composant | Port | Rôle |
|---|---|---|
| Gateway | 8080 | Point d'entrée unique : validation du jeton JWT, CORS, routage |
| Eureka | 8761 | Découverte des services |
| User Service | 8081 | Comptes, connexion, parcelles (géométrie GeoJSON) |
| Change Analysis | 8082 | Orchestre une analyse : images, détection, suivi, comparaison, risque |
| Decline Risk | 8084 | Évaluation du risque et liste des arbres à inspecter |
| Field Inspection | 8085 | Missions d'inspection et observations de terrain |
| Tree Tracking | 8086 | Identité stable des arbres, observations et instantanés par date |
| Workers Python | 8000 | Détection des couronnes, comparaison entre dates, détection en direct |
| Interface | 3000 | Next.js |

Chaque service a sa propre base MySQL. Un identifiant venant d'un autre service est une simple référence, sans clé
étrangère entre services.

| Partie | Technologies |
|---|---|
| Services | Java 17, Spring Boot 4.2, Spring Cloud (Gateway, Eureka, OpenFeign), Spring Security (JWT HS256), MySQL 8.4, RabbitMQ |
| Workers | Python 3.12, FastAPI, ONNX Runtime (YOLO11n, Siamese CNN), OpenCV |
| Interface | Next.js 16, React 19, TypeScript, Tailwind CSS, Leaflet |
| Outils | Maven, npm, Docker, GitHub Actions, Jenkins |

Le détail des workers (endpoints, modèles, mesures) est dans [python-workers/README.md](python-workers/README.md) ;
celui de chaque service dans [technical-handbook/](technical-handbook/).

## Installation complète

### Prérequis

- Java 17 ou plus (testé avec Temurin 25) ; Maven est fourni par `./mvnw` dans chaque service
- Node.js 20 ou plus (testé avec 22) et npm
- Python 3.12 ou plus
- Docker, pour MySQL
- Git

### Configuration

Les variables sont listées dans `.env.example` (racine) et `frontend/olivesmart-client/.env.example`. Aucun secret n'est
stocké dans le dépôt.

| Variable | Utilisée par | Rôle |
|---|---|---|
| `MYSQL_ROOT_PASSWORD`, `MYSQL_PORT` | services Java | Accès MySQL ; les bases sont créées au premier démarrage |
| `JWT_SECRET` | tous les services | Secret de signature, au moins 32 caractères, identique partout |
| `EUREKA_URL` | services Java | `http://localhost:8761/eureka/` |
| `WORKERS_URL` | Change Analysis, Gateway | Adresse des workers, défaut `http://localhost:8000` |
| `MESSAGING_ENABLED` | Decline Risk, Change Analysis | `false` pour se passer de RabbitMQ |
| `FI_DB_USER`, `FI_DB_PASSWORD` | Field Inspection | Compte MySQL du service |
| `NEXT_PUBLIC_API_MODE` | interface | `mock` (démonstration) ou `real` (appelle la Gateway) |
| `NEXT_PUBLIC_API_BASE_URL` | interface | Adresse de la Gateway, défaut `http://localhost:8080` |

### Lancement

Dans l'ordre : MySQL, Eureka, les services métier, la Gateway, les workers, l'interface.

```bash
# 1. MySQL
docker run -d --name olivesmart-mysql -p 127.0.0.1:3306:3306 -e MYSQL_ROOT_PASSWORD=<mot de passe> mysql:8.4

# 2. Services Java, un par un : eureka-server, user-service, tree-tracking-service, decline-risk-service,
#    field-inspection-service, change-analysis-service, gateway
cd backend/<service> && ./mvnw -DskipTests package
java -jar target/<service>-0.0.1-SNAPSHOT.jar

# 3. Workers
cd python-workers
python3 -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt
OLIVESMART_STORAGE_DIR=./storage uvicorn app.main:app --port 8000

# 4. Interface
cd frontend/olivesmart-client
cp .env.example .env.local
npm install && npm run dev
```

### Vérifier que tout tourne

| Adresse | Attendu |
|---|---|
| `http://localhost:8761` | Tableau Eureka avec les 6 services enregistrés |
| `http://localhost:8000/docs` | Swagger des workers |
| `http://localhost:8081/swagger-ui/index.html` | Swagger de User Service (même chemin sur 8082, 8084, 8085, 8086) |
| `http://localhost:3000` | Page de connexion |

L'interface n'a pas de page d'inscription ; le premier compte se crée par l'API :

```bash
curl -X POST http://localhost:8080/api/auth/register -H "Content-Type: application/json" \
  -d '{"email":"inspecteur@exemple.ma","password":"<mot de passe>","fullName":"Inspecteur Demo","role":"INSPECTOR"}'
```

`ifra/docker-compose.yaml` décrit aussi une pile Docker Compose (voir l'en-tête du fichier). Nous ne l'avons pas revalidée
avec les derniers jars : le lancement ci-dessus est celui que nous utilisons. Pour les workers seuls :
`docker compose -f ifra/docker-compose.yaml up -d --build workers`.

## API

Tous les appels passent par la Gateway (`http://localhost:8080`) avec l'en-tête `Authorization: Bearer <jeton>`, sauf
l'inscription et la connexion.

| Méthode | Chemin | Description |
|---|---|---|
| POST | `/api/auth/register`, `/api/auth/login` | Création de compte, connexion (jeton JWT) |
| GET | `/api/users/me` | Profil de l'utilisateur connecté |
| GET, POST, PUT | `/api/parcels`, `/api/parcels/{id}` | Parcelles (géométrie Polygon GeoJSON) |
| POST | `/api/tree-changes/imagery` | Dépôt d'une image (multipart : `file`, `acquisitionDate`, `gsdCm`), renvoie l'emprise |
| POST, GET | `/api/tree-changes/jobs`, `/api/tree-changes/jobs/{id}` | Lancement et suivi d'une analyse |
| GET | `/api/tree-changes/jobs/{id}/results` | Indicateurs de changement par arbre |
| GET | `/api/parcels/{id}/trees`, `/api/trees/{id}` | Arbres suivis d'une parcelle, détail d'un arbre |
| GET | `/api/trees/{id}/snapshots` | Historique des couronnes d'un arbre |
| GET | `/api/trees/{id}/risk-assessments` | Évaluations de risque d'un arbre |
| GET | `/api/inspections/candidates` | Arbres à inspecter |
| POST, GET | `/api/inspection-missions`, `/api/inspection-missions/{id}` | Missions d'inspection |
| POST, GET | `/api/inspections`, `/api/trees/{id}/inspections` | Observations de terrain |
| GET | `/api/reference-data/inspections` | Données de référence (inspections confirmées) |
| POST, GET | `/api/live/**` | Détection en direct (flux d'événements), voir [python-workers/README.md](python-workers/README.md) |

Chaque service expose Swagger UI (`/swagger-ui/index.html`) et son document OpenAPI (`/v3/api-docs`) sur son propre port,
sans jeton. Pour exécuter un endpoint protégé, passer par la Gateway avec `curl` ou par l'application.

<details>
<summary>Captures Swagger</summary>

![Swagger Change Analysis](screenshots/13-swagger-change-analysis.png)
![Schémas Change Analysis](screenshots/18-swagger-schemas.png)
![Swagger Tree Tracking](screenshots/14-swagger-tree-tracking.png)
![Swagger Decline Risk](screenshots/15-swagger-decline-risk.png)
![Swagger Field Inspection](screenshots/16-swagger-field-inspection.png)
![Swagger User Service](screenshots/17-swagger-user-service.png)

</details>

## Tests et intégration continue

```bash
cd backend/<service> && ./mvnw verify                 # chaque service Java
cd python-workers && pytest                           # workers
cd frontend/olivesmart-client && npm run lint && npm run typecheck && npm test
```

La même suite tourne à chaque push et pull request vers `main` et `integration`, sur deux outils :

- GitHub Actions : `.github/workflows/ci.yml` et `backend-ci.yml` ;
- Jenkins : `jenkins/ci.groovy`, qui reprend exactement les mêmes jobs (installation dans [jenkins/README.md](jenkins/README.md)).

Dernier passage Jenkins : 9 jobs sur 9 réussis (frontend 42 tests, workers 116 tests, services Java 203 tests), avec une
base MySQL 8.4 éphémère pour User Service, Tree Tracking et Field Inspection.

## Résultats et limites

Les scores sont mesurés sur des données tenues à l'écart de l'entraînement et lues une seule fois. Le détail par modèle est
dans [python-workers/README.md](python-workers/README.md).

| Modèle | Mesure |
|---|---|
| Détecteur drone v4 (YOLO11n) | F1 0,97 à Meknès ; champs grecs tenus à l'écart : précision 0,84, rappel 0,94 |
| Détecteur drone v4, oliveraies d'un type jamais vu | précision 0,38, rappel 0,41 : pas fiable hors de ce qu'il a appris |
| Disparitions entre deux dates, mode par défaut | précision 0,90 au Maroc, rappel plus faible |
| Disparitions, mode « large » (v7) | Pouilles : rappel 0,74, précision 0,71 ; Meknès : précision 0,96 |

Limites connues :

- **Hors de la zone d'entraînement, les modèles sont moins bons.** Une région, une saison ou un type de plantation
  différent fait baisser les scores ; le transfert au Maroc reste une hypothèse à confirmer sur le terrain.
- **Étiquettes.** Une partie des vérités de test vient de lectures d'images, pas de visites de terrain. Une relecture
  humaine à l'aveugle de 300 points des tests de disparition donne 87,5 % d'accord avec ces lectures (kappa 0,80) et
  confirme 111 disparitions sur 128.
- **Sentinel-2 n'est pas utilisable pour compter les arbres.** À 10 m par pixel, une couronne (3 à 6 m) est plus petite
  qu'un pixel : le worker refuse ces images (`INCOMPATIBLE_RESOLUTION`). La recherche Sentinel-2 est codée mais n'a pas été
  testée de bout en bout (pas d'identifiants Copernicus).
- **Analyses temporelles sur images de drone.** Le modèle Siamese ne traite que des images à 0,5 m par pixel ; sur une
  image de drone, l'analyse détecte et suit les arbres mais ne calcule pas d'indicateur de changement (`OUT_OF_MODEL_DOMAIN`).
- **Missions.** Le service n'a pas d'endpoint « lister les missions » (absent du cahier des charges) : l'interface retient
  dans le navigateur les missions qu'elle a créées.

## Reproduire les modèles

L'étude Deep Learning (données, découpages, entraînements, évaluations) est dans un dépôt à part :
[Yagashirag77/Projet-Deep-Learning](https://github.com/Yagashirag77/Projet-Deep-Learning). Ce dépôt-ci ne contient que les
modèles exportés en ONNX (`python-workers/models/`), chacun accompagné d'un fichier JSON : normalisation, seuil, provenance.

Règles suivies pour chaque modèle :

- **Découpage par région.** Les arbres d'une même zone restent dans la même partition, avec un tampon de 50 m entre
  régions, pour qu'un arbre voisin ne se retrouve pas à la fois en apprentissage et en test.
- **Réglages sur la validation seule.** Seuils et choix de modèle sont figés avant la lecture du test.
- **Test lu une seule fois.** Les scripts de lecture refusent de tourner une seconde fois (`choix_fige.json`,
  `test_ouvert.json`).
- **Plusieurs graines.** Le Siamese CNN de l'application est un ensemble de 5 graines.

```bash
git clone https://github.com/Yagashirag77/Projet-Deep-Learning
cd Projet-Deep-Learning && pip install -r requirements.txt
python scripts/validation_regionale.py protocole      # régions et tampon de 50 m
python scripts/validation_regionale.py entrainer      # réseaux, par région tenue à l'écart
python scripts/validation_regionale.py classique      # références ML sur les mêmes vignettes
python scripts/validation_regionale_eval.py scores    # AP par région
```

Versions : Python 3.12, PyTorch 2.15 (CUDA, RTX 4060), scikit-learn 1.9.1, ONNX Runtime 1.32. Le test
`python-workers/tests/test_siamese_reference.py` vérifie que le worker redonne les scores de l'étude (écart maximal 1,5e-7).

## Données et crédits

- Imagerie satellite : Esri World Imagery et Esri Wayback (© Esri, Maxar, Earthstar Geographics), affichée avec son
  attribution et non redistribuée.
- OliveTreeCrownsDb : photos de drone annotées (Meknès), entraînement et test du détecteur drone.
- OQDS (Pouilles, WorldView-2 2019 et 2021) : entraînement et test de la comparaison entre dates.
- Recherche de lieu : OpenStreetMap (Nominatim) et Photon.

## Contribuer

1. Créer une branche depuis `integration` (`git checkout -b feature/ma-fonctionnalite`)
2. Lancer les tests de la partie modifiée (voir [Tests](#tests-et-intégration-continue))
3. Ouvrir une pull request vers `integration` ; la CI doit passer

## Équipe

Équipe OLV-6 :

- Abderrahmane Techa : https://github.com/AxTcH4
- Salma Nazih : https://github.com/salmanazih
- Yassine Gartite : https://github.com/Yagashirag77

## Licence

Code sous licence MIT, voir [LICENSE](LICENSE). Les images satellite affichées restent la propriété de leurs
fournisseurs (voir [Données et crédits](#données-et-crédits)) et ne sont pas couvertes par cette licence.
