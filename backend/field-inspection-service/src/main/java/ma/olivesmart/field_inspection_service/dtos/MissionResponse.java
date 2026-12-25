package ma.olivesmart.field_inspection_service.dtos;

import ma.olivesmart.field_inspection_service.domains.MissionStatus;
import java.time.Instant;
import java.util.UUID;

public record MissionResponse(UUID id, String title, MissionStatus status, Instant plannedAt, UUID createdBy) {}
