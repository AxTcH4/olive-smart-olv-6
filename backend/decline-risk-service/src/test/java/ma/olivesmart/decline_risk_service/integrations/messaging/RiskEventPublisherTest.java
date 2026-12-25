package ma.olivesmart.decline_risk_service.integrations.messaging;

import ma.olivesmart.decline_risk_service.config.MessagingProperties;
import ma.olivesmart.decline_risk_service.domains.RiskAssessmentCompleted;
import ma.olivesmart.decline_risk_service.domains.RiskEvaluation;
import ma.olivesmart.decline_risk_service.domains.RiskStatus;
import ma.olivesmart.decline_risk_service.entities.RiskAnalysis;
import org.junit.jupiter.api.Test;
import org.mockito.ArgumentCaptor;
import org.springframework.amqp.AmqpConnectException;
import org.springframework.amqp.core.Message;
import org.springframework.amqp.rabbit.core.RabbitTemplate;
import tools.jackson.databind.JsonNode;
import tools.jackson.databind.json.JsonMapper;

import java.util.List;
import java.util.UUID;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatCode;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.ArgumentMatchers.anyString;
import static org.mockito.ArgumentMatchers.eq;
import static org.mockito.Mockito.doThrow;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.verify;

/** RiskAssessmentCompleted : enveloppe du rapport (section 4.3.4) et candidats à l'inspection. */
class RiskEventPublisherTest {

    private final JsonMapper jsonMapper = JsonMapper.builder().findAndAddModules().build();
    private final RabbitTemplate rabbitTemplate = mock(RabbitTemplate.class);
    private final RiskEventPublisher publisher = new RiskEventPublisher(rabbitTemplate, jsonMapper, new MessagingProperties());

    @Test
    void publie_les_arbres_a_inspecter_avec_leur_riskAnalysisId() {
        UUID jobId = UUID.randomUUID();
        UUID parcelId = UUID.randomUUID();
        RiskAnalysis low = analysis(RiskStatus.LOW_RISK, 0.2);
        RiskAnalysis high = analysis(RiskStatus.HIGH_RISK, 0.8);
        RiskAnalysis inspect = analysis(RiskStatus.INSPECTION_REQUIRED, 0.95);

        publisher.onRiskAssessmentCompleted(new RiskAssessmentCompleted(parcelId,
                new RiskEvaluation(jobId, List.of(low, high, inspect), List.of())));

        ArgumentCaptor<Message> captor = ArgumentCaptor.forClass(Message.class);
        verify(rabbitTemplate).send(eq("olivesmart.events"), eq("RiskAssessmentCompleted"), captor.capture());
        JsonNode event = jsonMapper.readTree(captor.getValue().getBody());
        assertThat(event.get("eventType").asString()).isEqualTo("RiskAssessmentCompleted");
        assertThat(event.get("producer").asString()).isEqualTo("decline-risk-service");
        assertThat(event.get("correlationId").asString()).isEqualTo(jobId.toString());
        assertThat(event.get("eventId").asString()).isNotBlank();
        assertThat(event.get("occurredAt").asString()).isNotBlank();
        JsonNode payload = event.get("payload");
        assertThat(payload.get("analysisJobId").asString()).isEqualTo(jobId.toString());
        assertThat(payload.get("parcelId").asString()).isEqualTo(parcelId.toString());
        assertThat(payload.get("evaluatedCount").asInt()).isEqualTo(3);
        assertThat(payload.get("inspectionCandidates")).hasSize(2);
        assertThat(payload.get("inspectionCandidates").get(0).get("riskAnalysisId").asString()).isEqualTo(high.getId().toString());
        assertThat(captor.getValue().getMessageProperties().getContentType()).isEqualTo("application/json");
    }

    @Test
    void broker_indisponible_l_evaluation_n_echoue_pas() {
        doThrow(new AmqpConnectException(new java.net.ConnectException("refused")))
                .when(rabbitTemplate).send(anyString(), anyString(), any(Message.class));
        RiskEvaluation evaluation = new RiskEvaluation(UUID.randomUUID(), List.of(analysis(RiskStatus.HIGH_RISK, 0.8)), List.of());

        assertThatCode(() -> publisher.onRiskAssessmentCompleted(new RiskAssessmentCompleted(UUID.randomUUID(), evaluation)))
                .doesNotThrowAnyException();
    }

    private static RiskAnalysis analysis(RiskStatus status, double score) {
        RiskAnalysis analysis = new RiskAnalysis();
        analysis.setId(UUID.randomUUID());
        analysis.setTreeId(UUID.randomUUID());
        analysis.setStatus(status);
        analysis.setDeclineScore(score);
        return analysis;
    }
}
