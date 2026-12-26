package ma.olivesmart.analysisservice.integrations;

import ma.olivesmart.analysisservice.integrations.dto.AcquisitionCandidate;
import ma.olivesmart.analysisservice.config.ImageryProperties;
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
    private final ma.olivesmart.analysisservice.repositories.UploadedImageRepository uploadedImages;

    public LocalArchiveImageryProvider(ImageryProperties properties,
                                       ma.olivesmart.analysisservice.repositories.UploadedImageRepository uploadedImages) {
        this.properties = properties;
        this.uploadedImages = uploadedImages;
    }

    @Override
    public List<AcquisitionCandidate> findAcquisitions(Map<String, Object> parcelGeometry, LocalDate dateFrom, LocalDate dateTo) {
        List<AcquisitionCandidate> found = new java.util.ArrayList<>(properties.getLocalArchive().stream()
                .filter(image -> !image.getDate().isBefore(dateFrom) && !image.getDate().isAfter(dateTo))
                .map(image -> new AcquisitionCandidate("LOCAL_ARCHIVE",
                        image.getReference() != null ? image.getReference() : image.getPath(),
                        image.getDate(), image.getPath()))
                .toList());
        // images deposees par l'utilisateur dont l'emprise recouvre la parcelle (le worker verifie la couverture exacte)
        double[] parcel = ma.olivesmart.analysisservice.services.UploadedImageService.bbox(parcelGeometry);
        uploadedImages.findByAcquisitionDateBetweenOrderByAcquisitionDate(dateFrom, dateTo).stream()
                .filter(i -> i.getMinLon() <= parcel[2] && i.getMaxLon() >= parcel[0]
                        && i.getMinLat() <= parcel[3] && i.getMaxLat() >= parcel[1])
                .forEach(i -> found.add(new AcquisitionCandidate("LOCAL_ARCHIVE", i.getSourceReference() + "#" + i.getId(),
                        i.getAcquisitionDate(), i.getImageReference())));
        found.sort(Comparator.comparing(AcquisitionCandidate::acquisitionDate));
        return found;
    }
}
