package ma.olivesmart.analysisservice.integrations.dto;

import java.time.LocalDate;

/** Acquisition trouvée par le fournisseur d'imagerie, avant son enregistrement chez tree-tracking-service. */
public record AcquisitionCandidate(String source, String sourceReference, LocalDate acquisitionDate, String imageReference) {
}
