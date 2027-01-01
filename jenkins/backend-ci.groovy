// Traduction Jenkins de .github/workflows/backend-ci.yml (workflow réutilisable appelé par ci.groovy).
// Chaque job GitHub devient une branche parallèle « backend / <job> », sur son propre agent et sa propre copie du dépôt.

def jobs(actions) {
    // Identifiants jetables des conteneurs MySQL de ces jobs uniquement, comme dans backend-ci.yml.
    def jobs = [:]

    jobs['backend / field-inspection'] = {
        withEnv([
            'FI_TEST_DB_URL=jdbc:mysql://127.0.0.1:3306/field_inspection_test_db',
            'FI_TEST_DB_USERNAME=fi_test',
            'FI_TEST_DB_PASSWORD=ci-test-password',
        ]) {
            actions.fieldInspection('backend-field-inspection', [
                MYSQL_ROOT_PASSWORD: 'ci-root-password',
                MYSQL_DATABASE     : 'field_inspection_test_db',
                MYSQL_USER         : 'fi_test',
                MYSQL_PASSWORD     : 'ci-test-password',
            ])
        }
    }

    jobs['backend / eureka-server'] = {
        actions.eurekaServer('backend-eureka-server')
    }

    jobs['backend / gateway'] = {
        actions.javaService('backend-gateway', 'gateway')
    }

    jobs['backend / user-service'] = {
        withEnv([
            'SPRING_DATASOURCE_URL=jdbc:mysql://127.0.0.1:3306/user_db',
            'SPRING_DATASOURCE_USERNAME=root',
            'SPRING_DATASOURCE_PASSWORD=ci-root-password',
            'JWT_SECRET=ci-only-secret-key-not-for-production-0123456789',
        ]) {
            actions.javaService('backend-user-service', 'user-service', [
                MYSQL_ROOT_PASSWORD: 'ci-root-password',
                MYSQL_DATABASE     : 'user_db',
            ])
        }
    }

    jobs['backend / tree-tracking'] = {
        withEnv([
            'SPRING_DATASOURCE_URL=jdbc:mysql://127.0.0.1:3306/tree_tracking_db',
            'SPRING_DATASOURCE_USERNAME=root',
            'SPRING_DATASOURCE_PASSWORD=ci-root-password',
            'JWT_SECRET=ci-only-secret-key-not-for-production-0123456789',
        ]) {
            actions.javaService('backend-tree-tracking', 'tree-tracking-service', [
                MYSQL_ROOT_PASSWORD: 'ci-root-password',
                MYSQL_DATABASE     : 'tree_tracking_db',
            ])
        }
    }

    // Tests sur H2 en mémoire avec les autres services simulés : pas de conteneur MySQL.
    jobs['backend / change-analysis'] = {
        actions.javaService('backend-change-analysis', 'change-analysis-service')
    }

    jobs['backend / decline-risk'] = {
        actions.javaService('backend-decline-risk', 'decline-risk-service')
    }

    return jobs
}

return this
