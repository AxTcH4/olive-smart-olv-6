package ma.olivesmart.field_inspection_service.dtos;

import ma.olivesmart.field_inspection_service.domains.TreeCondition;
import java.time.Instant;
import java.util.UUID;

public record ReferenceDataCriteria(UUID treeId, TreeCondition confirmedCondition, Instant from, Instant to) {}
