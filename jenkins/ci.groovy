// Traduction Jenkins de .github/workflows/ci.yml, à l'identique : mêmes déclencheurs, mêmes jobs, mêmes commandes.
// Job Jenkins « Multibranch Pipeline », Script Path : jenkins/ci.groovy (voir jenkins/README.md).

pipeline {
    agent none

    options {
        // concurrency: group = workflow + ref, cancel-in-progress: true
        disableConcurrentBuilds(abortPrevious: true)
    }

    stages {
        stage('CI') {
            // on: push et pull_request vers main et integration
            when {
                anyOf {
                    branch 'main'
                    branch 'integration'
                    changeRequest target: 'main'
                    changeRequest target: 'integration'
                }
            }
            steps {
                script {
                    def actions
                    def backendCi
                    node {
                        checkout scm
                        actions = load 'jenkins/actions.groovy'
                        backendCi = load 'jenkins/backend-ci.groovy'
                    }

                    def jobs = [:]

                    // jobs.frontend (ubuntu-latest, Node 22, working-directory: frontend/olivesmart-client)
                    jobs['frontend'] = {
                        actions.job('frontend', 'node:22', actions.NPM_CACHE) {
                            dir('frontend/olivesmart-client') {
                                sh 'npm ci'
                                sh 'npm run lint'
                                sh 'npm run typecheck'
                                sh 'npm test'
                                sh 'npm run build:mock'
                            }
                        }
                    }

                    // jobs.python-worker : uses ./.github/actions/python-service/worker
                    jobs['python-worker'] = {
                        actions.pythonWorker('python-worker')
                    }

                    // jobs.backend : uses ./.github/workflows/backend-ci.yml (ses jobs s'affichent « backend / ... »)
                    jobs.putAll(backendCi.jobs(actions))

                    parallel jobs
                }
            }
        }
    }
}
