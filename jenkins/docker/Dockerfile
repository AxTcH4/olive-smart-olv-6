# Jenkins du projet : controleur avec client Docker, plugins du pipeline et job multibranche deja configure.
FROM jenkins/jenkins:lts-jdk21
USER root
RUN apt-get update \
 && (apt-get install -y --no-install-recommends docker-cli || apt-get install -y --no-install-recommends docker.io) \
 && rm -rf /var/lib/apt/lists/* \
 && docker --version
USER jenkins
RUN jenkins-plugin-cli --plugins workflow-aggregator workflow-multibranch pipeline-model-definition git \
    branch-api cloudbees-folder docker-workflow pipeline-stage-view pipeline-graph-view
ENV JAVA_OPTS="-Djenkins.install.runSetupWizard=false"
COPY init.groovy.d/ /usr/share/jenkins/ref/init.groovy.d/
