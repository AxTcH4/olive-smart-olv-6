package ma.olivesmart.field_inspection_service.dtos;

import jakarta.validation.constraints.NotBlank;
import java.time.Instant;

public record CreateMissionRequest(@NotBlank String title, Instant plannedAt) {}
