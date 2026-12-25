# Field Inspection Service (BF13–BF16)

Spring Boot 4.2 / Java 17 service owning missions, human-confirmed tree inspections, photo references and the
reference-data export. Source of truth: `oliveSmart_sprints.pdf` (this README replaces the outdated repo-level description for this service).

## Public endpoints (PDF Table 32)
`GET /api/inspections/candidates` · `POST /api/inspection-missions` · `GET /api/inspection-missions/{missionId}` ·
`POST /api/inspections` · `GET /api/trees/{treeId}/inspections` · `GET /api/reference-data/inspections`
Reached through the Gateway (route `field-inspection-service`), default port 8085.

## Local database (Docker, no scripts, no Compose)
Credentials live in `.env.local` (copy `.env.example`; git-ignored). Create the MySQL 8.4 container once:
```
set -a; . ./.env.local; set +a
docker run -d --name olivesmart-fi-mysql -p 127.0.0.1:3307:3306 -v olivesmart-fi-mysql-data:/var/lib/mysql \
  -e MYSQL_ROOT_PASSWORD -e MYSQL_DATABASE=field_inspection_db -e MYSQL_USER="$FI_DB_USER" -e MYSQL_PASSWORD="$FI_DB_PASSWORD" \
  --health-cmd 'mysqladmin ping -h 127.0.0.1 -uroot -p"$MYSQL_ROOT_PASSWORD" --silent' --health-interval 5s --health-retries 20 \
  mysql:8.4
# test database + a test user that can only see it
docker exec -e MYSQL_PWD="$MYSQL_ROOT_PASSWORD" olivesmart-fi-mysql mysql -uroot -e \
  "CREATE DATABASE field_inspection_test_db; CREATE USER '$FI_TEST_DB_USER'@'%' IDENTIFIED BY '$FI_TEST_DB_PASSWORD'; GRANT ALL ON field_inspection_test_db.* TO '$FI_TEST_DB_USER'@'%';"
```
Later: `docker start olivesmart-fi-mysql`. Run the app with `set -a; . ./.env.local; set +a` and the `local` profile (insecure mode, see below), e.g.
`JAVA_HOME=<jdk17> mvn -f ../pom.xml -pl field-inspection-service -am -Dmaven.compiler.source=17 -Dmaven.compiler.target=17 spring-boot:run -Dspring-boot.run.profiles=local`
(Eureka must be reachable, or set `EUREKA_URL`). Shipping-phase database provisioning (Kubernetes etc.) is out of scope here.

## Tests (real MySQL, dedicated test DB)
```
set -a; . ./.env.local; set +a
cd .. && JAVA_HOME=<jdk17> mvn -pl field-inspection-service -am -Dmaven.compiler.source=17 -Dmaven.compiler.target=17 test
```
A test-classpath `TestDatabaseGuard` aborts the run unless the datasource is `field_inspection_test_db`.
Always build through the reactor (`-am`): a stale `api-contract` jar may exist in `~/.m2`. The two `-Dmaven.compiler.*` flags are needed because `api-contract` declares Java 25.

## Configuration (environment)
`FI_DB_URL`, `FI_DB_USERNAME`, `FI_DB_PASSWORD`; `EUREKA_URL`; `SERVER_PORT`; `DECLINE_RISK_URL` / `TREE_TRACKING_URL` (empty = Eureka discovery);
`SPRING_SECURITY_OAUTH2_RESOURCESERVER_JWT_JWK_SET_URI` or `..._ISSUER_URI`; `OLIVESMART_SECURITY_ENABLED` (default true).

## Security status (NOT compliant yet)
JWT bearer gate with 401 in `ApiResponse` format. `SecurityStartupGuard` refuses to start when security is disabled under a production
profile (`prod`/`production`, an assumption), when disabled outside `local`/`test`, when enabled without a verification source,
when `local`/`test` is combined with a production profile, or when the flag is not `true`/`false`. **Not implemented / unspecified:** 403 rules,
extraction of the user identity (`inspectorId`, `createdBy` stay null), protection of internal endpoints and service-to-service authentication,
a real issuer. Never run the `local` profile in a shared environment.

## Assumptions (recorded in PROGRESS.md)
Mission initial status `PLANNED`; `missionId` and `riskAnalysisId` optional; candidate response is ids-only and its Decline Risk schema is
unverified; tree positions unresolved; HTTP 413 unresolved (no attachment contract); 409 mapped but never raised; 503 for unavailable siblings;
error code strings and reference-data filters are assumptions.

## Docker image
Build the jar through the reactor, then `docker build -t olivesmart/field-inspection-service:0.0.1 .` (see `Dockerfile`).
