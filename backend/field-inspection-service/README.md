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
`JWT_SECRET` (HS256, shared with the Gateway and User Service; no default, at least 32 bytes) or, instead of it,
`SPRING_SECURITY_OAUTH2_RESOURCESERVER_JWT_JWK_SET_URI` / `..._ISSUER_URI`; `OLIVESMART_SECURITY_ENABLED` (default true).
Exactly one verification source is allowed; with `JWT_SECRET` the key is the UTF-8 bytes of the secret, HS256 only, default `exp`/`nbf`
validation, no issuer check, as in the Gateway.

## Security status (NOT compliant yet)
JWT bearer gate with 401 in `ApiResponse` format. `SecurityStartupGuard` refuses to start when security is disabled under a production
profile (`prod`/`production`, an assumption), when disabled outside `local`/`test`, when enabled without a verification source,
when `local`/`test` is combined with a production profile, or when the flag is not `true`/`false`. **Not implemented / unspecified:** 403 rules,
protection of internal endpoints and service-to-service authentication,
a real issuer. **Identity:** `createdBy` / `inspectorId` are read from the JWT subject, which must be a canonical UUID. A missing or non-UUID subject on a write (mission or inspection creation) is rejected with 401 `INVALID_IDENTITY`; it is never converted or generated. This needs User Service to issue the user's UUID as `sub` (it currently issues its numeric id). With security off (`local`/`test`) there is no identity and both columns stay null. Never run the `local` profile in a shared environment.

## Assumptions (recorded in PROGRESS.md)
Mission initial status `PLANNED`; `missionId` and `riskAnalysisId` optional; candidate response is ids-only and its Decline Risk schema is
unverified; tree positions unresolved; HTTP 413 unresolved (no attachment contract); 409 mapped but never raised; 503 for unavailable siblings;
error code strings and reference-data filters are assumptions.

## Circuit breakers (Resilience4j)
**Decision.** The spec (section 2.6.3, PDF p.22) calls Resilience4j "envisageable" and asks for its integration to be evaluated against real
needs. The team evaluated it and decided to protect Field Inspection's two downstream REST dependencies. They are the only circuit breakers in
the project; the Gateway and the other services have none.

**What is protected.** Two independent instances, `treeTracking` (call to Tree Tracking, `FeignTreeTrackingClient`) and `declineRisk` (call to
Decline Risk, `FeignRiskCandidatesClient`). Each wraps only the remote call, inside the adapter, so the existing exception translation is unchanged.

**Why plain Resilience4j and not the Spring Boot starter.** `resilience4j-circuitbreaker` and `resilience4j-micrometer` 2.4.0 get their version
from the Spring Cloud 2026.0.0 BOM (through the Spring Cloud CircuitBreaker 5.1.0 BOM, which imports the Resilience4j 2.4.0 BOM), so they stay aligned
with this project's Boot 4.2.0 / Spring Cloud versions. That same Resilience4j 2.4.0 BOM does list `resilience4j-spring-boot3`, so a version for the
starter is available; it is not used because it is built for Spring Boot 3 and its compatibility with Boot 4.2.0 has not been verified. Wrapping
the adapters directly also makes each state transition testable.

**Behaviour.**
- Timeouts stay: the circuit breaker complements the Feign connect (2000 ms) and read (5000 ms) timeouts, it does not replace them.
- No retries anywhere: retrying a failing dependency multiplies its load.
- While a circuit is OPEN the dependency is not called, and the caller gets the same `UpstreamUnavailableException`, so the API answers the
  existing HTTP 503 with code `UPSTREAM_UNAVAILABLE`. The "fallback" is this controlled failure on purpose: no empty list and no default value
  is returned, because that would hide an outage as if it were real data.
- Tree Tracking's 404 ("tree not found") is a business answer: it is ignored by the breaker (neither success nor failure) and still returns `false`.
- A Decline Risk response that breaks the assumed schema is a contract problem, checked after the call, and does not count as a dependency failure.

**Settings** (all in `application.properties`, prefix `olivesmart.resilience.circuit-breaker.<tree-tracking|decline-risk>`).
The spec gives no thresholds, so these are assumptions:
- `sliding-window-size=10`, `minimum-number-of-calls=5`: judge the last 10 calls but only after 5, so a single failure at startup cannot open a circuit.
- `failure-rate-threshold=50`: open when half the window failed.
- `wait-duration-in-open-state=10s`: with a 5 s read timeout this allows a recovery probe roughly every two timeouts without hammering the dependency.
- `permitted-calls-in-half-open-state=3`: three probes decide between CLOSED and OPEN.
- Automatic OPEN to HALF_OPEN transition is on so the exported state metric is accurate without traffic.
Tune them from the observed metrics once real traffic exists.

## Metrics
`/actuator/prometheus` (Prometheus text format) is exposed. It is not on the permitted list in `SecurityConfig`: with security on it needs a JWT like
every endpoint except `/actuator/health`, and it is open only under the `local` profile (where every endpoint is open, and which the startup guard
refuses to combine with a production profile). Scraping a secured deployment is an open decision, see `ifra/observability/README.md`.
Metric names verified in the real output include `http_server_requests_seconds_count`, `jvm_memory_used_bytes` and
`resilience4j_circuitbreaker_state{name="treeTracking"|"declineRisk"}`, `..._not_permitted_calls_total`, `..._failure_rate`.
Tracing and logging settings are described in `ifra/observability/INSTRUMENTATION.md`.

## Docker image
Build the jar through the reactor, then `docker build -t olivesmart/field-inspection-service:0.0.1 .` (see `Dockerfile`).
