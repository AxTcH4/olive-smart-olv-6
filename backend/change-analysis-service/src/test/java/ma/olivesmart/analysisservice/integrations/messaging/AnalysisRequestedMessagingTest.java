package ma.olivesmart.analysisservice.integrations.messaging;

import ma.olivesmart.analysisservice.domains.AnalysisStatus;
import ma.olivesmart.analysisservice.entities.AnalysisJob;
import ma.olivesmart.analysisservice.exceptions.MessageBrokerUnavailableException;
import ma.olivesmart.analysisservice.exceptions.UserServiceUnavailableException;
import ma.olivesmart.analysisservice.services.AnalysisJobService;
import ma.olivesmart.analysisservice.services.AnalysisOrchestrator;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.mockito.ArgumentCaptor;
import org.springframework.amqp.AmqpConnectException;
import org.springframework.amqp.AmqpRejectAndDontRequeueException;
import org.springframework.amqp.core.Message;
import org.springframework.amqp.core.MessageProperties;
import tools.jackson.databind.json.JsonMapper;

import java.time.LocalDate;
import java.util.Map;
import java.util.Optional;
import java.util.UUID;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.ArgumentMatchers.eq;
import static org.mockito.Mockito.doThrow;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.never;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.when;

/** Événement AnalysisRequested : publication, consommation, doublons et messages illisibles. */
class AnalysisRequestedMessagingTest {

    private final JsonMapper jsonMapper = JsonMapper.builder().findAndAddModules().build();
    private AnalysisJobService jobService;
    private AnalysisOrchestrator orchestrator;
    private EventPublisher publisher;
    private AnalysisRequestedListener listener;
    private AnalysisJob job;

    @BeforeEach
    void setUp() {
        jobService = mock(AnalysisJobService.class);
        orchestrator = mock(AnalysisOrchestrator.class);
        publisher = mock(EventPublisher.class);
        listener = new AnalysisRequestedListener(jobService, orchestrator, jsonMapper);
        job = new AnalysisJob();
        job.setId(UUID.randomUUID());
        job.setParcelId(UUID.randomUUID());
        job.setDateFrom(LocalDate.of(2019, 1, 1));
        job.setDateTo(LocalDate.of(2021, 12, 31));
        job.setStatus(AnalysisStatus.PENDING);
    }

    @Test
    void la_creation_publie_un_evenement_au_format_du_rapport() {
        new RabbitAnalysisLauncher(publisher, jobService).launch(job, Map.of());

        @SuppressWarnings("unchecked")
        ArgumentCaptor<IntegrationEvent<AnalysisRequestedPayload>> captor = ArgumentCaptor.forClass(IntegrationEvent.class);
        verify(publisher).publish(captor.capture());
        IntegrationEvent<AnalysisRequestedPayload> event = captor.getValue();
        assertThat(event.eventType()).isEqualTo("AnalysisRequested");
        assertThat(event.producer()).isEqualTo("change-analysis-service");
        assertThat(event.correlationId()).isEqualTo(job.getId());
        assertThat(event.eventId()).isNotNull();
        assertThat(event.occurredAt()).isNotNull();
        assertThat(event.payload()).isEqualTo(new AnalysisRequestedPayload(job.getId(), job.getParcelId(),
                job.getDateFrom(), job.getDateTo(), Map.of()));
    }

    @Test
    void broker_indisponible_le_job_echoue_et_le_client_recoit_503() {
        doThrow(new AmqpConnectException(new java.net.ConnectException("refused"))).when(publisher).publish(any());

        assertThatThrownBy(() -> new RabbitAnalysisLauncher(publisher, jobService).launch(job, Map.of()))
                .isInstanceOf(MessageBrokerUnavailableException.class);
        verify(jobService).fail(eq(job.getId()), eq("MESSAGE_BROKER_UNAVAILABLE"), any());
    }

    @Test
    void un_job_pending_est_execute() throws Exception {
        Map<String, Object> geometry = Map.of("type", "Polygon");
        when(jobService.findOptional(job.getId())).thenReturn(Optional.of(job));
        when(jobService.parcelGeometry(job.getParcelId())).thenReturn(geometry);

        listener.onAnalysisRequested(message(job));

        verify(orchestrator).run(job.getId(), geometry);
    }

    @Test
    void un_message_rejoue_pour_un_job_deja_traite_est_ignore() throws Exception {
        job.setStatus(AnalysisStatus.COMPLETED);
        when(jobService.findOptional(job.getId())).thenReturn(Optional.of(job));

        listener.onAnalysisRequested(message(job));

        verify(orchestrator, never()).run(any(), any());
    }

    @Test
    void parcelle_illisible_le_job_echoue_sans_execution() throws Exception {
        when(jobService.findOptional(job.getId())).thenReturn(Optional.of(job));
        when(jobService.parcelGeometry(job.getParcelId())).thenThrow(new UserServiceUnavailableException("down"));

        listener.onAnalysisRequested(message(job));

        verify(jobService).fail(job.getId(), "USER_SERVICE_UNAVAILABLE", "down");
        verify(orchestrator, never()).run(any(), any());
    }

    @Test
    void la_geometrie_transportee_par_l_evenement_evite_de_relire_la_parcelle() throws Exception {
        when(jobService.findOptional(job.getId())).thenReturn(java.util.Optional.of(job));
        Map<String, Object> geometry = Map.of("type", "Polygon");
        IntegrationEvent<AnalysisRequestedPayload> event = IntegrationEvent.of(IntegrationEvent.ANALYSIS_REQUESTED, job.getId(),
                new AnalysisRequestedPayload(job.getId(), job.getParcelId(), job.getDateFrom(), job.getDateTo(), geometry));

        listener.onAnalysisRequested(new Message(jsonMapper.writeValueAsBytes(event), new MessageProperties()));

        verify(jobService, never()).parcelGeometry(any());
        verify(orchestrator).run(job.getId(), geometry);
    }

    @Test
    void un_message_illisible_part_dans_la_file_des_messages_non_traites() {
        Message garbage = new Message("pas du json".getBytes(), new MessageProperties());

        assertThatThrownBy(() -> listener.onAnalysisRequested(garbage))
                .isInstanceOf(AmqpRejectAndDontRequeueException.class);
        verify(orchestrator, never()).run(any(), any());
    }

    private Message message(AnalysisJob job) throws Exception {
        IntegrationEvent<AnalysisRequestedPayload> event = IntegrationEvent.of(IntegrationEvent.ANALYSIS_REQUESTED, job.getId(),
                new AnalysisRequestedPayload(job.getId(), job.getParcelId(), job.getDateFrom(), job.getDateTo()));
        return new Message(jsonMapper.writeValueAsBytes(event), new MessageProperties());
    }
}
