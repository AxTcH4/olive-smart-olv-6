OLIVESMART
==========

_Suivre chaque olivier dans le temps, détecter ceux qui dépérissent et envoyer les inspecteurs au bon endroit_

Aperçu
------

OliveSmart est une plateforme de suivi temporel des oliviers (sujet OLV-6). À partir d'une image aérienne d'une parcelle,
elle détecte les couronnes des arbres, donne à chaque arbre une identité stable d'une date à l'autre, mesure l'évolution de
chaque couronne et désigne les arbres à inspecter sur le terrain. L'inspecteur confirme ensuite l'état réel de l'arbre
(sain, stressé ou mort) et ce retour est conservé.

La plateforme est composée de microservices Spring Boot, de workers Python pour le traitement d'image et d'une interface
Next.js, le tout derrière une passerelle d'API unique.

Pourquoi OliveSmart ?
---------------------

Le projet aide à repérer tôt les oliviers en difficulté, sans parcourir toute la parcelle à pied. Ses fonctions principales :

### Import d'une parcelle à partir d'une image

L'utilisateur dépose une image de drone (GeoTIFF, ou JPEG avec position GPS). L'emprise de l'image devient la parcelle.

### Détection des couronnes

Un modèle YOLO11n (ONNX), entraîné sur le jeu de données OliveTreeCrownsDb, détecte les couronnes sur les images à très haute
résolution. Un détecteur OpenCV prend le relais pour des images de 0,3 à 0,7 m par pixel.

### Suivi arbre par arbre

Tree Tracking rattache les observations de chaque date au même arbre et conserve l'historique complet de ses couronnes.

### Risque de dépérissement

Decline Risk calcule un score à partir des indicateurs de changement et propose les arbres qui nécessitent une inspection.

### Inspection de terrain

Les missions d'inspection et les observations de l'inspecteur sont enregistrées par Field Inspection et relues dans l'application.

### Une seule porte d'entrée

La passerelle (Gateway) authentifie chaque appel par jeton JWT et route vers le bon service, découvert par Eureka.

Construit avec
--------------

![Spring Boot](https://img.shields.io/badge/Spring_Boot-6DB33F?style=for-the-badge&logo=springboot&logoColor=white)
![Java](https://img.shields.io/badge/Java-ED8B00?style=for-the-badge&logo=openjdk&logoColor=white)
![Spring Cloud](https://img.shields.io/badge/Spring_Cloud-6DB33F?style=for-the-badge&logo=spring&logoColor=white)
![MySQL](https://img.shields.io/badge/MySQL-4479A1?style=for-the-badge&logo=mysql&logoColor=white)
![Next.js](https://img.shields.io/badge/Next.js-000000?style=for-the-badge&logo=nextdotjs&logoColor=white)
![React](https://img.shields.io/badge/React-20232A?style=for-the-badge&logo=react&logoColor=61DAFB)
![TypeScript](https://img.shields.io/badge/TypeScript-3178C6?style=for-the-badge&logo=typescript&logoColor=white)
![Tailwind CSS](https://img.shields.io/badge/Tailwind_CSS-06B6D4?style=for-the-badge&logo=tailwindcss&logoColor=white)
![Leaflet](https://img.shields.io/badge/Leaflet-199900?style=for-the-badge&logo=leaflet&logoColor=white)
![Python](https://img.shields.io/badge/Python-3776AB?style=for-the-badge&logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-009688?style=for-the-badge&logo=fastapi&logoColor=white)
![ONNX](https://img.shields.io/badge/ONNX_Runtime-005CED?style=for-the-badge&logo=onnx&logoColor=white)
![OpenCV](https://img.shields.io/badge/OpenCV-5C3EE8?style=for-the-badge&logo=opencv&logoColor=white)
![Docker](https://img.shields.io/badge/Docker-2496ED?style=for-the-badge&logo=docker&logoColor=white)

Architecture logicielle
-----------------------

```mermaid
flowchart LR
    UI[Interface Next.js] -->|JWT| GW[Gateway :8080]
    GW --> US[User Service :8081]
    GW --> CA[Change Analysis :8082]
    GW --> TT[Tree Tracking :8086]
    GW --> DR[Decline Risk :8084]
    GW --> FI[Field Inspection :8085]
    CA -->|images, détection| PW[Workers Python :8000]
    CA -->|observations| TT
    CA -->|indicateurs| DR
    DR -->|arbres| TT
    FI -->|arbres| TT
    FI -->|candidats| DR
    EU[(Eureka :8761)] -.-> GW
    US --- DB1[(MySQL)]
    TT --- DB2[(MySQL)]
    CA --- DB3[(MySQL)]
    DR --- DB4[(MySQL)]
    FI --- DB5[(MySQL)]
```

| Composant | Rôle |
|---|---|
| Gateway | Point d'entrée unique, validation du jeton JWT, CORS, routage |
| User Service | Comptes, connexion, parcelles (géométrie GeoJSON) |
| Change Analysis | Orchestre une analyse : images, détection, suivi, comparaison, risque |
| Tree Tracking | Identité stable des arbres, observations et instantanés par date |
| Decline Risk | Évaluation du risque et liste des arbres à inspecter |
| Field Inspection | Missions d'inspection et observations de terrain |
| Workers Python | Détection des couronnes (YOLO / OpenCV) et comparaison entre dates (Siamese) |

Chaque service possède sa base MySQL. Les identifiants venant d'un autre service sont de simples références, sans clé étrangère
entre services.

Table des matières
------------------

- [Aperçu](#aperçu)
- [Architecture logicielle](#architecture-logicielle)
- [Documentation de l'API](#documentation-de-lapi)
- [Pour commencer](#pour-commencer)
  - [Prérequis](#prérequis)
  - [Installation](#installation)
- [Utilisation](#utilisation)
- [Résultats de détection et limites](#résultats-de-détection-et-limites)
- [Contribuer](#contribuer)
- [Contact](#contact)
- [Licence](#licence)

---

Documentation de l'API
----------------------

Tous les appels de l'interface passent par la passerelle (`http://localhost:8080`) avec l'en-tête `Authorization: Bearer <jeton>`,
sauf l'inscription et la connexion.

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

Chaque service est documenté avec Swagger UI (springdoc-openapi, OpenAPI 3.1) pour comprendre et tester les endpoints depuis le navigateur.

**URL Swagger** (ports par défaut, un par service) :

| Service | Swagger UI | Document OpenAPI |
|---|---|---|
| User Service | `http://localhost:8081/swagger-ui/index.html` | `http://localhost:8081/v3/api-docs` |
| Change Analysis | `http://localhost:8082/swagger-ui/index.html` | `http://localhost:8082/v3/api-docs` |
| Decline Risk | `http://localhost:8084/swagger-ui/index.html` | `http://localhost:8084/v3/api-docs` |
| Field Inspection | `http://localhost:8085/swagger-ui/index.html` | `http://localhost:8085/v3/api-docs` |
| Tree Tracking | `http://localhost:8086/swagger-ui/index.html` | `http://localhost:8086/v3/api-docs` |
| Workers Python | `http://localhost:8000/docs` | `http://localhost:8000/openapi.json` |

Les pages Swagger sont accessibles sans jeton. L'exécution d'un endpoint protégé (User Service, Field Inspection) exige le jeton JWT,
que l'interface Swagger n'est pas configurée pour envoyer : pour ces appels, utiliser la passerelle avec `curl` ou l'application.

### Écrans d'exemple

#### Swagger Change Analysis : vue d'ensemble des endpoints

![Swagger Change Analysis](screenshots/13-swagger-change-analysis.png)

#### Modèles et schémas : structure des données de chaque endpoint

![Schémas Change Analysis](screenshots/18-swagger-schemas.png)

#### Autres services

![Swagger Tree Tracking](screenshots/14-swagger-tree-tracking.png)

![Swagger Decline Risk](screenshots/15-swagger-decline-risk.png)

![Swagger Field Inspection](screenshots/16-swagger-field-inspection.png)

![Swagger User Service](screenshots/17-swagger-user-service.png)

---

Pour commencer
--------------

### Prérequis

- **Java** 17 ou plus (testé avec Temurin 25)
- **Maven** (wrapper `./mvnw` fourni dans chaque service)
- **Node.js** 20 ou plus (testé avec 22) et **npm**
- **Python** 3.12 ou plus pour les workers
- **Docker** pour MySQL
- **Git**

### Installation

1. **Cloner le dépôt**

   ```bash
   git clone https://github.com/AxTcH4/olive-smart-olv-6
   cd olive-smart-olv-6
   git checkout integration
   ```

2. **Préparer la configuration** : les services lisent des variables d'environnement (liste dans `.env.example`). Il faut au minimum
   un mot de passe MySQL et un secret JWT d'au moins 32 caractères, identique pour tous les services. Aucun secret n'est stocké
   dans le dépôt.

3. **Compiler les services Java** (un par un)

   ```bash
   cd backend/<service> && ./mvnw -DskipTests package
   ```

   Services : `eureka-server`, `user-service`, `tree-tracking-service`, `decline-risk-service`, `field-inspection-service`,
   `change-analysis-service`, `gateway`.

4. **Installer les workers Python**

   ```bash
   cd python-workers
   python3 -m venv .venv && . .venv/bin/activate
   pip install -r requirements.txt
   ```

5. **Installer le frontend**

   ```bash
   cd frontend/olivesmart-client
   npm install
   cp .env.example .env.local
   ```

---

Utilisation
-----------

Démarrer d'abord MySQL, puis Eureka, les services métier et la passerelle, enfin le worker et l'interface.

1. **MySQL**

   ```bash
   docker run -d --name olivesmart-mysql -p 127.0.0.1:3306:3306 -e MYSQL_ROOT_PASSWORD=<mot de passe> mysql:8.4
   ```

2. **Services Java** : lancer chaque jar avec `JWT_SECRET`, le mot de passe de base et l'adresse d'Eureka
   (`EUREKA_URL=http://localhost:8761/eureka/`). Les ports par défaut sont Eureka 8761, User 8081, Change Analysis 8082,
   Decline Risk 8084, Field Inspection 8085, Tree Tracking 8086 et Gateway 8080. Les bases sont créées au premier
   démarrage. Decline Risk et Change Analysis se lancent avec `MESSAGING_ENABLED=false` (RabbitMQ n'est pas nécessaire).

   ```bash
   java -jar backend/<service>/target/<service>-0.0.1-SNAPSHOT.jar
   ```

3. **Worker Python**

   ```bash
   cd python-workers
   OLIVESMART_STORAGE_DIR=./storage uvicorn app.main:app --port 8000
   ```

   Change Analysis le joint par `WORKERS_URL` (défaut `http://localhost:8000`).

4. **Interface**

   ```bash
   cd frontend/olivesmart-client
   npm run dev
   ```

**Accéder à l'application**

- Interface : `http://localhost:3000`
- Passerelle : `http://localhost:8080`
- Workers (Swagger) : `http://localhost:8000/docs`

Le fichier `ifra/docker-compose.yaml` décrit aussi une pile Docker Compose des services Java (voir l'en-tête du fichier). Nous ne
l'avons pas revalidée avec les derniers jars : le démarrage ci-dessus est celui que nous avons exécuté.

**Créer un compte** : l'interface n'a pas de page d'inscription, le compte se crée par l'API.

```bash
curl -X POST http://localhost:8080/api/auth/register -H "Content-Type: application/json" \
  -d '{"email":"inspecteur@exemple.ma","password":"<mot de passe>","fullName":"Inspecteur Demo","role":"INSPECTOR"}'
```

### Parcours de l'application

**1. Connexion**

![Connexion](screenshots/01-connexion.png)

**2. Liste des parcelles**

![Parcelles](screenshots/02-parcelles.png)

**3. Importer une parcelle** : l'utilisateur dépose une image de drone, son emprise devient la parcelle.

![Importer une parcelle](screenshots/03-importer-parcelle.png)

**4. Parcelle, carte et arbres détectés** : après « Lancer une analyse », les couronnes détectées par YOLO sont suivies et affichées.

![Carte et arbres](screenshots/04-parcelle-carte-arbres.png)

**5. Suivi des arbres**

![Suivi des arbres](screenshots/05-arbres.png)

**6. Analyses temporelles**

![Analyses](screenshots/06-analyses.png)

![Détail d'une analyse](screenshots/07-analyse-detail.png)

**7. Niveaux de risque**

![Risques](screenshots/08-risques.png)

**8. Inspection de terrain** : candidats, missions, observations.

![Candidats à l'inspection](screenshots/09-candidats-inspection.png)

![Missions](screenshots/10-missions.png)

![Créer une mission](screenshots/11-mission-creer.png)

![Enregistrer une inspection](screenshots/12-inspection-creer.png)

---

Résultats de détection et limites
---------------------------------

**Détection mesurée.** Sur une photo de drone de la base OliveTreeCrownsDb (Meknès, 5472 × 3648 px, environ 1,7 cm par pixel),
le détecteur YOLO11n a trouvé 145 couronnes. Comparées aux 131 boîtes annotées à la main, 128 correspondent
(IoU ≥ 0,5) : précision 0,88, rappel 0,98, F1 0,93. Cette photo a pu faire partie des données d'entraînement : la fiche du
modèle annonce plutôt un F1 de 0,82 sur son jeu de test. Le géoréférencement d'un JPEG suppose une prise de vue verticale et la
taille de pixel saisie par l'utilisateur.

**Ce qui n'est pas réel dans la démonstration**

- **Imagerie satellite.** Le cahier des charges retient Sentinel-2 comme source initiale et demande d'évaluer sa résolution. À
  10 m par pixel, une couronne d'olivier (3 à 6 m) est plus petite qu'un pixel : le worker refuse ces images
  (`INCOMPATIBLE_RESOLUTION`). Le projet fonctionne donc avec des images fournies par l'utilisateur. La recherche Sentinel-2 est
  codée, mais nous ne l'avons pas testée de bout en bout (identifiants Copernicus non disponibles).
- **Comparaison entre dates.** Le modèle Siamese ne traite que des images à 0,5 m par pixel. Sur des images de drone, il
  ignore tous les arbres (`OUT_OF_MODEL_DOMAIN`) : l'analyse détecte et suit les arbres, mais ne produit pas d'indicateur de changement.
- **Scores de risque de la démonstration.** Ils sont simulés (indicateurs de changement injectés pour des arbres réellement
  détectés). Le calcul du risque et la liste des candidats sont réels, mais les indicateurs d'entrée ne viennent pas d'une
  mesure.
- **Une image par parcelle.** Importer une seconde image crée une seconde parcelle.
- **Missions.** Le service n'a pas de point d'accès « lister les missions » (absent du cahier des charges) : l'interface retient
  dans le navigateur les missions qu'elle a créées.

Contribuer
----------

Les contributions sont bienvenues :

1. Forker le dépôt
2. Créer une branche de fonctionnalité (`git checkout -b feature/ma-fonctionnalite`)
3. Valider les changements (`git commit -m "feat: ..."`)
4. Pousser la branche (`git push origin feature/ma-fonctionnalite`)
5. Ouvrir une Pull Request

Contact
=======

Équipe OLV-6 :

- axtch4 : https://github.com/AxTcH4
- salmanazih : https://github.com/salmanazih
- Yagashirag77 : https://github.com/Yagashirag77

