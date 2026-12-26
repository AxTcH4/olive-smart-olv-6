package ma.olivesmart.field_inspection_service.services;

import ma.olivesmart.field_inspection_service.domains.MissionDefaults;
import ma.olivesmart.field_inspection_service.dtos.*;
import ma.olivesmart.field_inspection_service.entities.InspectionMission;
import ma.olivesmart.field_inspection_service.entities.TreeInspection;
import ma.olivesmart.field_inspection_service.exceptions.ResourceNotFoundException;
import ma.olivesmart.field_inspection_service.exceptions.UpstreamUnavailableException;
import ma.olivesmart.field_inspection_service.integrations.RiskCandidatesClient;
import ma.olivesmart.field_inspection_service.integrations.TreeTrackingClient;
import ma.olivesmart.field_inspection_service.mappers.InspectionMapper;
import ma.olivesmart.field_inspection_service.queries.ReferenceDataQuery;
import ma.olivesmart.field_inspection_service.repositories.InspectionRepository;
import ma.olivesmart.field_inspection_service.repositories.MissionRepository;
import java.time.Clock;
import java.time.Instant;
import java.util.List;
import java.util.UUID;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

/**
 * Remote calls (Tree Tracking, Decline Risk) are made BEFORE any write and outside a transaction;
 * the final save is a single repository transaction. confirmedCondition always comes from the request.
 */
@Service
public class InspectionService {

    private final MissionRepository missions;
    private final InspectionRepository inspections;
    private final ReferenceDataQuery referenceData;
    private final RiskCandidatesClient candidatesClient;
    private final TreeTrackingClient treeTracking;
    private final InspectionMapper mapper;
    private final Clock clock;

    public InspectionService(MissionRepository missions, InspectionRepository inspections, ReferenceDataQuery referenceData,
                             RiskCandidatesClient candidatesClient, TreeTrackingClient treeTracking,
                             InspectionMapper mapper, Clock clock) {
        this.missions = missions;
        this.inspections = inspections;
        this.referenceData = referenceData;
        this.candidatesClient = candidatesClient;
        this.treeTracking = treeTracking;
        this.mapper = mapper;
        this.clock = clock;
    }

    /** @param createdBy the authenticated user's UUID, or null when security is off. */
    public MissionResponse createMission(CreateMissionRequest request, UUID createdBy) {
        InspectionMission saved = missions.save(InspectionMission.create(
                request.title(), request.plannedAt(), MissionDefaults.INITIAL_STATUS, createdBy));
        return mapper.toResponse(saved);
    }

    @Transactional(readOnly = true)
    public MissionResponse getMission(UUID missionId) {
        return mapper.toResponse(missions.findById(missionId)
                .orElseThrow(() -> new ResourceNotFoundException("Mission not found: " + missionId)));
    }

    /** @param inspectorId the authenticated user's UUID, or null when security is off. */
    public InspectionResponse createInspection(CreateInspectionRequest request, UUID inspectorId) {
        InspectionMission mission = null;
        if (request.missionId() != null) {
            mission = missions.findById(request.missionId())
                    .orElseThrow(() -> new ResourceNotFoundException("Mission not found: " + request.missionId()));
        }
        requireTree(request.treeId());
        TreeInspection inspection = TreeInspection.create(mission, request.treeId(), request.riskAnalysisId(), inspectorId,
                request.confirmedCondition(), request.notes(), Instant.now(clock));
        if (request.photos() != null) {
            request.photos().forEach(p -> inspection.addPhoto(p.storageReference(), p.capturedAt()));
        }
        return mapper.toResponse(inspections.save(inspection));
    }

    public List<InspectionResponse> getTreeInspections(UUID treeId) {
        requireTree(treeId);
        return inspections.findByTreeIdOrderByInspectedAtDesc(treeId).stream().map(mapper::toResponse).toList();
    }

    public List<CandidateResponse> getCandidates() {
        return candidatesClient.listCandidates().stream().map(mapper::toResponse).toList();
    }

    @Transactional(readOnly = true)
    public List<ReferenceLabelResponse> getReferenceLabels(ReferenceDataCriteria criteria) {
        return referenceData.findValidated(criteria).stream().map(mapper::toLabel).toList();
    }

    private void requireTree(UUID treeId) throws UpstreamUnavailableException {
        if (!treeTracking.exists(treeId)) {
            throw new ResourceNotFoundException("Tree not found: " + treeId);
        }
    }
}
