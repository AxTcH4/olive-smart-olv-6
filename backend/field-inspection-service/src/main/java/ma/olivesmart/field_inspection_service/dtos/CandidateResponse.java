package ma.olivesmart.field_inspection_service.dtos;

import java.util.UUID;

/** UNVERIFIED shape (U7, approved as provisional ids-only). No coordinates. */
public record CandidateResponse(UUID treeId, UUID riskAnalysisId) {}
