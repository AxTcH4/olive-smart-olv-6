package ma.olivesmart.analysisservice.infrastructure.client;

import ma.olivesmart.analysisservice.infrastructure.client.dto.AcquisitionCandidate;

import java.time.LocalDate;
import java.util.List;
import java.util.Map;

/**
 * Recherche des acquisitions disponibles pour une parcelle et une période (rapport, figure 19).
 * Le téléchargement de l'image est fait par l'Image Processing Worker.
 */
public interface ImageryProviderClient {

    /** @return les acquisitions trouvées, de la plus ancienne à la plus récente */
    List<AcquisitionCandidate> findAcquisitions(Map<String, Object> parcelGeometry, LocalDate dateFrom, LocalDate dateTo);
}
