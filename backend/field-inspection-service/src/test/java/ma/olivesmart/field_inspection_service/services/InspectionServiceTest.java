package ma.olivesmart.field_inspection_service.services;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.Mockito.*;

import ma.olivesmart.field_inspection_service.domains.*;
import ma.olivesmart.field_inspection_service.dtos.*;
import ma.olivesmart.field_inspection_service.entities.*;
import ma.olivesmart.field_inspection_service.exceptions.*;
import ma.olivesmart.field_inspection_service.integrations.*;
import ma.olivesmart.field_inspection_service.mappers.InspectionMapper;
import ma.olivesmart.field_inspection_service.queries.ReferenceDataQuery;
import ma.olivesmart.field_inspection_service.repositories.*;
import java.time.*;
import java.util.*;
import org.junit.jupiter.api.Test;

class InspectionServiceTest {

    private final MissionRepository missions = mock(MissionRepository.class);
    private final InspectionRepository inspections = mock(InspectionRepository.class);
    private final ReferenceDataQuery query = mock(ReferenceDataQuery.class);
    private final RiskCandidatesClient risk = mock(RiskCandidatesClient.class);
    private final TreeTrackingClient tree = mock(TreeTrackingClient.class);
    private final Clock clock = Clock.fixed(Instant.parse("2026-12-25T10:00:00Z"), ZoneOffset.UTC);
    private final InspectionService service =
            new InspectionService(missions, inspections, query, risk, tree, new InspectionMapper(), clock);

    private static final UUID TREE = UUID.randomUUID();
    private static final UUID USER = UUID.randomUUID();

    private static CreateInspectionRequest req(UUID mission, UUID riskId) {
        return new CreateInspectionRequest(mission, TREE, riskId, TreeCondition.MORT, "dry",
                List.of(new PhotoRequest("s3://p1", null)));
    }

    @Test void missionStartsPlannedAndIsSaved() {
        when(missions.save(any())).thenAnswer(i -> i.getArgument(0));
        MissionResponse r = service.createMission(new CreateMissionRequest("Block A", null), USER);
        assertThat(r.status()).isEqualTo(MissionStatus.PLANNED);
        assertThat(r.createdBy()).isEqualTo(USER);
        assertThat(r.title()).isEqualTo("Block A");
    }

    @Test void unknownMissionIs404() {
        when(missions.findById(any())).thenReturn(Optional.empty());
        assertThatThrownBy(() -> service.getMission(UUID.randomUUID())).isInstanceOf(ResourceNotFoundException.class);
    }

    @Test void inspectionWithoutMissionOrRiskIsAccepted() {
        when(tree.exists(TREE)).thenReturn(true);
        when(inspections.save(any())).thenAnswer(i -> i.getArgument(0));
        InspectionResponse r = service.createInspection(req(null, null), USER);
        assertThat(r.inspectorId()).isEqualTo(USER);
        assertThat(r.missionId()).isNull();
        assertThat(r.riskAnalysisId()).isNull();
        assertThat(r.confirmedCondition()).isEqualTo(TreeCondition.MORT); // from the request, never inferred
        assertThat(r.inspectedAt()).isEqualTo(clock.instant());
        assertThat(r.photos()).hasSize(1);
        verifyNoInteractions(missions);
    }

    @Test void givenMissionMustExist() {
        when(missions.findById(any())).thenReturn(Optional.empty());
        assertThatThrownBy(() -> service.createInspection(req(UUID.randomUUID(), null), USER))
                .isInstanceOf(ResourceNotFoundException.class);
        verifyNoInteractions(tree);
        verify(inspections, never()).save(any());
    }

    @Test void unknownTreeIs404AndNothingIsWritten() {
        when(tree.exists(TREE)).thenReturn(false);
        assertThatThrownBy(() -> service.createInspection(req(null, UUID.randomUUID()), USER))
                .isInstanceOf(ResourceNotFoundException.class);
        verify(inspections, never()).save(any());
    }

    @Test void upstreamFailureWritesNothing() {
        when(tree.exists(TREE)).thenThrow(new UpstreamUnavailableException("down", null));
        assertThatThrownBy(() -> service.createInspection(req(null, null), USER)).isInstanceOf(UpstreamUnavailableException.class);
        verify(inspections, never()).save(any());
        verifyNoMoreInteractions(inspections);
    }

    @Test void treeHistoryIs404ForUnrecognisedTree() {
        when(tree.exists(TREE)).thenReturn(false);
        assertThatThrownBy(() -> service.getTreeInspections(TREE)).isInstanceOf(ResourceNotFoundException.class);
        verifyNoInteractions(inspections);
    }

    @Test void treeHistoryUpstreamFailureIs503Path() {
        when(tree.exists(TREE)).thenThrow(new UpstreamUnavailableException("down", null));
        assertThatThrownBy(() -> service.getTreeInspections(TREE)).isInstanceOf(UpstreamUnavailableException.class);
    }

    @Test void candidatesAreMappedWithoutAnyInventedFields() {
        UUID a = UUID.randomUUID();
        when(risk.listCandidates()).thenReturn(List.of(new RiskCandidate(TREE, a)));
        assertThat(service.getCandidates()).containsExactly(new CandidateResponse(TREE, a));
    }

    @Test void referenceLabelsDelegateToQuery() {
        TreeInspection i = TreeInspection.create(null, TREE, null, null, TreeCondition.SAIN, null, clock.instant());
        when(query.findValidated(any())).thenReturn(List.of(i));
        List<ReferenceLabelResponse> out = service.getReferenceLabels(new ReferenceDataCriteria(null, null, null, null));
        assertThat(out).singleElement().satisfies(l -> assertThat(l.confirmedCondition()).isEqualTo(TreeCondition.SAIN));
    }
}
