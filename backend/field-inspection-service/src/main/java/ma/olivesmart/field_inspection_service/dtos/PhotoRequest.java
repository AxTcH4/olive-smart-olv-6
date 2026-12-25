package ma.olivesmart.field_inspection_service.dtos;

import jakarta.validation.constraints.NotBlank;
import java.time.Instant;

public record PhotoRequest(@NotBlank String storageReference, Instant capturedAt) {}
