// Traduction Jenkins des actions composites de .github/actions (mêmes étapes, mêmes commandes, même ordre).
//
// Correspondance avec GitHub Actions :
//   runs-on: ubuntu-latest + actions/checkout  -> node { checkout scm } : agent et copie du dépôt propres à chaque job
//   actions/setup-java, setup-node, setup-python -> image Docker officielle de la même version
//   cache: maven / npm / pip                    -> volume Docker nommé par job (le cache ne change aucune vérification)
//   services: mysql                              -> conteneur mysql:8.4 avec le même health-check ; le job partage son
//                                                  réseau, donc 127.0.0.1:3306 reste l'adresse utilisée par les tests

import groovy.transform.Field

@Field String NPM_CACHE = '/root/.npm'
@Field String PIP_CACHE = '/root/.cache/pip'
@Field String MAVEN_CACHE = '/root/.m2'

@Field String JAVA_25 = 'maven:3.9-eclipse-temurin-25'
@Field String JAVA_17 = 'maven:3.9-eclipse-temurin-17'
@Field String PYTHON_312 = 'python:3.12'

/**
 * Un job : agent neuf, checkout du dépôt, puis les étapes dans l'image demandée.
 * Avec `mysql`, le conteneur de service démarre d'abord sur le même agent et le job partage son réseau.
 * Le conteneur tourne en root comme le runner GitHub ; les fichiers créés sont rendus à l'utilisateur Jenkins à la fin.
 */
def job(String name, String image, String cacheDir, Map mysql = null, Closure body) {
    node {
        checkout scm
        def args = "-u root:root -v olivesmart-ci-${name}:${cacheDir}"
        if (mysql) {
            withMysql(mysql) { mysqlId ->
                runIn(image, "${args} --network container:${mysqlId}", body)
            }
        } else {
            runIn(image, args, body)
        }
    }
}

def runIn(String image, String args, Closure body) {
    docker.image(image).inside(args) {
        try {
            body()
        } finally {
            sh 'chown -R "$(stat -c %u:%g .)" . || true'
        }
    }
}

/** services: mysql (image mysql:8.4, mêmes variables, même health-check) ; les étapes attendent qu'il soit prêt. */
def withMysql(Map env, Closure body) {
    def envArgs = env.collect { k, v -> "-e ${k}=${v}" }.join(' ')
    def health = '--health-cmd="mysqladmin ping -h 127.0.0.1" --health-interval=5s --health-timeout=5s --health-retries=20'
    docker.image('mysql:8.4').withRun("${envArgs} ${health}") { c ->
        sh """
            while true; do
              status=\$(docker inspect -f '{{.State.Health.Status}}' ${c.id})
              [ "\$status" = healthy ] && break
              [ "\$status" = unhealthy ] && { echo 'MySQL service container is unhealthy'; exit 1; }
              sleep 5
            done
        """
        body(c.id)
    }
}

// .github/actions/python-service/worker/action.yml
def pythonWorker(String name) {
    job(name, PYTHON_312, PIP_CACHE) {
        dir('python-workers') {
            // Install dependencies
            sh 'python -m pip install -r requirements.txt'
            // Run tests
            sh 'python -m pytest -q'
        }
    }
}

// .github/actions/java-service/eureka-server/action.yml
def eurekaServer(String name) {
    job(name, JAVA_25, MAVEN_CACHE) {
        // Verify eureka-server
        dir('backend/eureka-server') {
            sh './mvnw -B verify'
        }
    }
}

// .github/actions/java-service/{gateway,user-service,tree-tracking,change-analysis,decline-risk}/action.yml
def javaService(String name, String serviceDir, Map mysql = null) {
    job(name, JAVA_25, MAVEN_CACHE, mysql) {
        // The backend reactor is not used: its module list is currently broken.
        // Install backend parent POM only
        dir('backend') {
            sh 'mvn -B -N install'
        }
        // Build and install api-contract
        dir('backend/api-contract') {
            sh 'mvn -B clean install -DskipTests'
        }
        // Verify <service>
        dir("backend/${serviceDir}") {
            sh './mvnw -B verify'
        }
    }
}

// .github/actions/java-service/field-inspection/action.yml (Java 17)
def fieldInspection(String name, Map mysql) {
    job(name, JAVA_17, MAVEN_CACHE, mysql) {
        // The backend reactor is not used: its module list is currently broken.
        // Install backend parent POM only
        dir('backend') {
            sh 'mvn -B -N install'
        }
        // api-contract targets Java 25 in its POM; the overrides keep it readable from Java 17.
        // Build and install api-contract
        dir('backend/api-contract') {
            sh 'mvn -B clean install -DskipTests -Dmaven.compiler.source=17 -Dmaven.compiler.target=17'
        }
        // Verify field-inspection-service
        dir('backend/field-inspection-service') {
            sh './mvnw -B verify'
        }
    }
}

return this
