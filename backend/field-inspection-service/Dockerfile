# Runtime image for the Field Inspection Service (NOT the MySQL image).
# The jar is built beforehand through the real Maven reactor (needs api-contract), from backend/:
#   JAVA_HOME=<jdk17> mvn -pl field-inspection-service -am -DskipTests \
#     -Dmaven.compiler.source=17 -Dmaven.compiler.target=17 package
# Build the image from this directory:  docker build -t olivesmart/field-inspection-service:0.0.1 .
FROM eclipse-temurin:17-jre

ARG JAR_FILE=target/field_inspection_service-0.0.1-SNAPSHOT.jar

RUN groupadd --system app && useradd --system --gid app --no-create-home app
WORKDIR /app
COPY ${JAR_FILE} /app/app.jar
USER app

EXPOSE 8085
# Configuration (DB, Eureka, JWT source, sibling URLs) comes from environment variables at run time;
# no credential is baked into the image. See README.md.
ENTRYPOINT ["java", "-jar", "/app/app.jar"]
