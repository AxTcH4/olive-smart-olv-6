# CI Jenkins

Traduction à l'identique de la CI GitHub Actions (`.github/`). Les jobs, commandes, versions, bases MySQL, variables
et déclencheurs sont les mêmes. Aucune vérification n'est ajoutée, retirée ou modifiée.

| GitHub Actions | Jenkins |
|---|---|
| `.github/workflows/ci.yml` | `jenkins/ci.groovy` |
| `.github/workflows/backend-ci.yml` | `jenkins/backend-ci.groovy` |
| `.github/actions/**/action.yml` | `jenkins/actions.groovy` (une fonction par action) |

## Jobs (en parallèle, comme sur GitHub)

| Job | Image | Étapes |
|---|---|---|
| `frontend` | `node:22` | `npm ci`, `npm run lint`, `npm run typecheck`, `npm test`, `npm run build:mock` |
| `python-worker` | `python:3.12` | `python -m pip install -r requirements.txt`, `python -m pytest -q` |
| `backend / field-inspection` | `maven:3.9-eclipse-temurin-17` + `mysql:8.4` | POM parent, api-contract en Java 17, `./mvnw -B verify` |
| `backend / eureka-server` | `maven:3.9-eclipse-temurin-25` | `./mvnw -B verify` |
| `backend / gateway` | `maven:3.9-eclipse-temurin-25` | POM parent, api-contract, `./mvnw -B verify` |
| `backend / user-service` | `maven:3.9-eclipse-temurin-25` + `mysql:8.4` | POM parent, api-contract, `./mvnw -B verify` |
| `backend / tree-tracking` | `maven:3.9-eclipse-temurin-25` + `mysql:8.4` | POM parent, api-contract, `./mvnw -B verify` |
| `backend / change-analysis` | `maven:3.9-eclipse-temurin-25` | POM parent, api-contract, `./mvnw -B verify` |
| `backend / decline-risk` | `maven:3.9-eclipse-temurin-25` | POM parent, api-contract, `./mvnw -B verify` |

## Correspondances

- `runs-on: ubuntu-latest` et `actions/checkout` : chaque job prend un agent, sa propre copie du dépôt et son conteneur.
- `setup-java`, `setup-node`, `setup-python` : image Docker officielle de la même version.
- `cache:` : un volume Docker par job (`olivesmart-ci-<job>`), qui garde les dépendances d'un build à l'autre.
- `services: mysql` : conteneur `mysql:8.4` avec les mêmes variables et le même health-check. Le job attend qu'il
  soit `healthy`, puis partage son réseau. Les tests gardent donc `127.0.0.1:3306`. Aucun port n'est publié sur l'agent,
  ce qui permet aux trois jobs MySQL de tourner en même temps, comme sur trois runners GitHub.
- `on: push / pull_request` vers `main` et `integration` : la CI ne s'exécute que pour ces branches et pour les pull
  requests qui les visent.
- `concurrency: cancel-in-progress` : `disableConcurrentBuilds(abortPrevious: true)`.

## Installation

1. Plugins : Pipeline, Pipeline: Multibranch, Git, GitHub Branch Source, Docker Pipeline.
2. Un agent avec Docker et le droit d'utiliser le démon Docker (utilisateur Jenkins dans le groupe `docker`).
3. Nouvel élément, **Multibranch Pipeline** :
   - Branch Sources : GitHub, dépôt de l'équipe ; découvrir les branches et les pull requests ;
   - Build Configuration : *by Jenkinsfile*, **Script Path `jenkins/ci.groovy`**.
