package ma.olivesmart.analysisservice.integrations.messaging;

import ma.olivesmart.analysisservice.entities.AnalysisJob;
import ma.olivesmart.analysisservice.exceptions.MessageBrokerUnavailableException;
import ma.olivesmart.analysisservice.services.AnalysisJobService;
import ma.olivesmart.analysisservice.services.AnalysisLauncher;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.amqp.AmqpException;
import org.springframework.boot.autoconfigure.condition.ConditionalOnProperty;
import org.springframework.stereotype.Component;

import java.util.Map;

/**
 * Publie AnalysisRequested (rapport, tableau 27) : producteur Change Analysis, consommateur l'orchestrateur
 * d'analyse. La demande reste dans la file durable si le service est occupé ou redémarre.
 * La géométrie n'est pas transportée : l'orchestrateur la relit dans user-service (données minimales).
 */
@Component
@ConditionalOnProperty(prefix = "olivesmart.messaging", name = "enabled", havingValue = "true", matchIfMissing = true)
public class RabbitAnalysisLauncher implements AnalysisLauncher {

    private static final Logger log = LoggerFactory.getLogger(RabbitAnalysisLauncher.class);

    private final EventPublisher publisher;
    private final AnalysisJobService jobService;

    public RabbitAnalysisLauncher(EventPublisher publisher, AnalysisJobService jobService) {
        this.publisher = publisher;
        this.jobService = jobService;
    }

    @Override
    public void launch(AnalysisJob job, Map<String, Object> parcelGeometry) {
        AnalysisRequestedPayload payload = new AnalysisRequestedPayload(job.getId(), job.getParcelId(), job.getDateFrom(), job.getDateTo(),
                parcelGeometry);
        try {
            publisher.publish(IntegrationEvent.of(IntegrationEvent.ANALYSIS_REQUESTED, job.getId(), payload));
        } catch (AmqpException e) {
            log.error("Publication de AnalysisRequested impossible pour le job {}", job.getId(), e);
            jobService.fail(job.getId(), "MESSAGE_BROKER_UNAVAILABLE", "RabbitMQ ne répond pas : l'analyse n'a pas été lancée.");
            throw new MessageBrokerUnavailableException("RabbitMQ ne répond pas : l'analyse n'a pas été lancée, réessayer plus tard.");
        }
    }
}
