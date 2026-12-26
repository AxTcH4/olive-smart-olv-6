package ma.olivesmart.analysisservice.integrations.dto;

import java.time.LocalDate;
import java.util.List;
import java.util.UUID;

/**
 * Lot d'observations d'une acquisition (ObservationBatchRequest du rapport, section 5.3),
 * produit par l'Image Processing Worker et transmis à tree-tracking-service.
 */
public record ObservationBatchDTO(UUID acquisitionId, LocalDate acquisitionDate, String source, String sourceReference,
                                  String imageReference, String detector, List<ObservationDTO> observations,
                                  @com.fasterxml.jackson.annotation.JsonInclude(com.fasterxml.jackson.annotation.JsonInclude.Include.NON_NULL)
                                  UUID parcelId) {

    /** Lot tel que produit par le worker (sans parcelle). */
    public ObservationBatchDTO(UUID acquisitionId, LocalDate acquisitionDate, String source, String sourceReference,
                               String imageReference, String detector, List<ObservationDTO> observations) {
        this(acquisitionId, acquisitionDate, source, sourceReference, imageReference, detector, observations, null);
    }

    /**
     * Le lot du rapport (section 5.3) ne porte pas la parcelle, mais tree-tracking-service doit savoir à quelle parcelle
     * rattacher une acquisition qu'il ne connaît pas encore : la parcelle de l'analyse est transmise en champ optionnel.
     */
    public ObservationBatchDTO withParcel(UUID parcel) {
        return new ObservationBatchDTO(acquisitionId, acquisitionDate, source, sourceReference, imageReference, detector,
                observations, parcel);
    }
}
