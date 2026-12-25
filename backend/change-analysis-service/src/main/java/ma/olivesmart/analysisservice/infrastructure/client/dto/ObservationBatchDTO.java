package ma.olivesmart.analysisservice.infrastructure.client.dto;

import java.time.LocalDate;
import java.util.List;
import java.util.UUID;

/**
 * Lot d'observations d'une acquisition (ObservationBatchRequest du rapport, section 5.3),
 * produit par l'Image Processing Worker et transmis à tree-tracking-service.
 */
public record ObservationBatchDTO(UUID acquisitionId, LocalDate acquisitionDate, String source, String sourceReference,
                                  String imageReference, String detector, List<ObservationDTO> observations) {
}
