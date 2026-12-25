package ma.olivesmart.field_inspection_service.dtos;

import java.time.Instant;
import java.util.UUID;

public record PhotoResponse(UUID id, String storageReference, Instant capturedAt) {}
