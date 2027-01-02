package ma.olivesmart.analysisservice.integrations.messaging;

import ma.olivesmart.analysisservice.domains.AnalysisStatus;
import ma.olivesmart.analysisservice.entities.AnalysisJob;
import ma.olivesmart.analysisservice.exceptions.AnalysisException;
import ma.olivesmart.analysisservice.services.AnalysisJobService;
import ma.olivesmart.analysisservice.services.AnalysisOrchestrator;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.amqp.AmqpRejectAndDontRequeueException;
import org.springframework.amqp.core.Message;
import org.springframework.amqp.rabbit.annotation.RabbitListener;
import org.springframework.boot.autoconfigure.condition.ConditionalOnProperty;
import org.springframework.stereotype.Component;
import tools.jackson.core.JacksonException;
import tools.jackson.core.type.TypeReference;
import tools.jackson.databind.json.JsonMapper;

import java.util.Map;
import java.util.Optional;

/**
 * Orchestrateur d'analyse, consommateur de AnalysisRequested. Le message est acquitté à la fin du traitement :
 * le nombre de consommateurs (olivesmart.analysis.concurrent-jobs) limite les analyses simultanées.
 * Un message rejoué pour un job qui n'est plus PENDING est ignoré : pas de double traitement (rapport, section 2.3.5).
 */
@Component
@ConditionalOnProperty(prefix = "olivesmart.messaging", name = "enabled", havingValue = "true", matchIfMissing = true)
public class AnalysisRequestedListener {

    private static final Logger log = LoggerFactory.getLogger(AnalysisRequestedListener.class);
    private static final TypeReference<IntegrationEvent<AnalysisRequestedPayload>> TYPE = new TypeReference<>() {
    };

    private final AnalysisJobService jobService;
    private final AnalysisOrchestrator orchestrator;
    private final JsonMapper jsonMapper;

    public AnalysisRequestedListener(AnalysisJobService jobService, AnalysisOrchestrator orchestrator, JsonMapper jsonMapper) {
        this.jobService = jobService;
        this.orchestrator = orchestrator;
        this.jsonMapper = jsonMapper;
    }

    @RabbitListener(queues = "${olivesmart.messaging.analysis-requested-queue:change-analysis.analysis-requested}",
            concurrency = "${olivesmart.analysis.concurrent-jobs:2}")
    public void onAnalysisRequested(Message message) {
        AnalysisRequestedPayload payload = parse(message);
        Optional<AnalysisJob> job = jobService.findOptional(payload.jobId());
        if (job.isEmpty() || job.get().getStatus() != AnalysisStatus.PENDING) {
            log.info("AnalysisRequested ignoré pour le job {} : déjà traité ou inconnu", payload.jobId());
            return;
        }
        Map<String, Object> geometry = payload.parcelGeometry();
        try {
            if (geometry == null) {
                geometry = jobService.parcelGeometry(payload.parcelId());
            }
        } catch (AnalysisException e) {
            jobService.fail(payload.jobId(), e.getCode(), e.getMessage());
            return;
        }
        orchestrator.run(payload.jobId(), geometry);
    }

    private AnalysisRequestedPayload parse(Message message) {
        try {
            IntegrationEvent<AnalysisRequestedPayload> event = jsonMapper.readValue(message.getBody(), TYPE);
            if (!IntegrationEvent.ANALYSIS_REQUESTED.equals(event.eventType()) || event.payload() == null
                    || event.payload().jobId() == null || event.payload().parcelId() == null) {
                throw new AmqpRejectAndDontRequeueException("Événement AnalysisRequested incomplet");
            }
            return event.payload();
        } catch (JacksonException e) {
            // message illisible : vers la file des messages non traités, sans boucle de rejeu
            throw new AmqpRejectAndDontRequeueException("Événement AnalysisRequested illisible", e);
        }
    }
}
