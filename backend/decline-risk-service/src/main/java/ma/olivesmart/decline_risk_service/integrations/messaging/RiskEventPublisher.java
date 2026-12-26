package ma.olivesmart.decline_risk_service.integrations.messaging;

import ma.olivesmart.decline_risk_service.config.MessagingProperties;
import ma.olivesmart.decline_risk_service.domains.RiskAssessmentCompleted;
import ma.olivesmart.decline_risk_service.domains.RiskEvaluation;
import ma.olivesmart.decline_risk_service.domains.RiskStatus;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.amqp.AmqpException;
import org.springframework.amqp.core.Message;
import org.springframework.amqp.core.MessageBuilder;
import org.springframework.amqp.core.MessageDeliveryMode;
import org.springframework.amqp.core.MessageProperties;
import org.springframework.amqp.rabbit.core.RabbitTemplate;
import org.springframework.boot.autoconfigure.condition.ConditionalOnProperty;
import org.springframework.stereotype.Component;
import org.springframework.transaction.event.TransactionPhase;
import org.springframework.transaction.event.TransactionalEventListener;
import tools.jackson.databind.json.JsonMapper;

import java.util.EnumSet;
import java.util.List;

/**
 * Publie RiskAssessmentCompleted (producteur Decline Risk, consommateur Field Inspection) une fois l'évaluation
 * enregistrée en base. Si RabbitMQ est indisponible, l'évaluation reste valide : Field Inspection retrouve
 * les candidats par GET /internal/inspection-candidates.
 */
@Component
@ConditionalOnProperty(prefix = "olivesmart.messaging", name = "enabled", havingValue = "true", matchIfMissing = true)
public class RiskEventPublisher {

    private static final Logger log = LoggerFactory.getLogger(RiskEventPublisher.class);
    private static final EnumSet<RiskStatus> CANDIDATES = EnumSet.of(RiskStatus.HIGH_RISK, RiskStatus.INSPECTION_REQUIRED);

    private final RabbitTemplate rabbitTemplate;
    private final JsonMapper jsonMapper;
    private final MessagingProperties properties;

    public RiskEventPublisher(RabbitTemplate rabbitTemplate, JsonMapper jsonMapper, MessagingProperties properties) {
        this.rabbitTemplate = rabbitTemplate;
        this.jsonMapper = jsonMapper;
        this.properties = properties;
    }

    @TransactionalEventListener(phase = TransactionPhase.AFTER_COMMIT, fallbackExecution = true)
    public void onRiskAssessmentCompleted(RiskAssessmentCompleted completed) {
        IntegrationEvent<RiskAssessmentCompletedPayload> event = toEvent(completed);
        Message message = MessageBuilder.withBody(jsonMapper.writeValueAsBytes(event))
                .setContentType(MessageProperties.CONTENT_TYPE_JSON)
                .setContentEncoding("UTF-8")
                .setMessageId(event.eventId().toString())
                .setCorrelationId(String.valueOf(event.correlationId()))
                .setType(event.eventType())
                .setDeliveryMode(MessageDeliveryMode.PERSISTENT)
                .build();
        try {
            rabbitTemplate.send(properties.getExchange(), event.eventType(), message);
        } catch (AmqpException e) {
            log.warn("RiskAssessmentCompleted non publié pour l'analyse {} : {}", event.correlationId(), e.getMessage());
        }
    }

    static IntegrationEvent<RiskAssessmentCompletedPayload> toEvent(RiskAssessmentCompleted completed) {
        RiskEvaluation evaluation = completed.evaluation();
        List<RiskAssessmentCompletedPayload.Candidate> candidates = evaluation.evaluated().stream()
                .filter(r -> CANDIDATES.contains(r.getStatus()))
                .map(r -> new RiskAssessmentCompletedPayload.Candidate(r.getTreeId(), r.getId(), r.getDeclineScore(), r.getStatus()))
                .toList();
        RiskAssessmentCompletedPayload payload = new RiskAssessmentCompletedPayload(evaluation.analysisJobId(),
                completed.parcelId(), evaluation.evaluated().size(), candidates);
        return IntegrationEvent.of(IntegrationEvent.RISK_ASSESSMENT_COMPLETED, evaluation.analysisJobId(), payload);
    }
}
