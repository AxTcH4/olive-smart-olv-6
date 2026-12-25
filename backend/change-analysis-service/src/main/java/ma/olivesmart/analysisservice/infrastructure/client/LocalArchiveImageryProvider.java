package ma.olivesmart.analysisservice.infrastructure.client;

import ma.olivesmart.analysisservice.infrastructure.client.dto.AcquisitionCandidate;
import ma.olivesmart.analysisservice.infrastructure.config.ImageryProperties;
import org.springframework.boot.autoconfigure.condition.ConditionalOnProperty;
import org.springframework.stereotype.Component;

import java.time.LocalDate;
import java.util.Comparator;
import java.util.List;
import java.util.Map;

/**
 * Archive d'images très haute résolution déjà disponibles (par exemple les orthophotos OQDS à 0,5 m).
 * Le worker vérifie lui-même que l'image couvre la parcelle.
 */
@Component
@ConditionalOnProperty(prefix = "olivesmart.imagery", name = "provider", havingValue = "local-archive", matchIfMissing = true)
public class LocalArchiveImageryProvider implements ImageryProviderClient {

    private final ImageryProperties properties;

    public LocalArchiveImageryProvider(ImageryProperties properties) {
        this.properties = properties;
    }

    @Override
    public List<AcquisitionCandidate> findAcquisitions(Map<String, Object> parcelGeometry, LocalDate dateFrom, LocalDate dateTo) {
        return properties.getLocalArchive().stream()
                .filter(image -> !image.getDate().isBefore(dateFrom) && !image.getDate().isAfter(dateTo))
                .sorted(Comparator.comparing(ImageryProperties.LocalImage::getDate))
                .map(image -> new AcquisitionCandidate("LOCAL_ARCHIVE",
                        image.getReference() != null ? image.getReference() : image.getPath(),
                        image.getDate(), image.getPath()))
                .toList();
    }
}
