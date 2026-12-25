package ma.olivesmart.analysisservice.services;

import ma.olivesmart.analysisservice.entities.AnalysisJob;

import java.util.Map;

/**
 * Lance l'exécution d'un job PENDING sans bloquer la requête HTTP (rapport, section 2.6) :
 * par RabbitMQ (événement AnalysisRequested) ou, sans broker, sur un exécuteur local.
 */
public interface AnalysisLauncher {

    void launch(AnalysisJob job, Map<String, Object> parcelGeometry);
}
