package ma.olivesmart.analysisservice.infrastructure.config;

import lombok.Getter;
import lombok.Setter;
import org.springframework.boot.context.properties.ConfigurationProperties;

import java.time.LocalDate;
import java.util.ArrayList;
import java.util.List;

/** Source d'imagerie (préfixe olivesmart.imagery). */
@Getter
@Setter
@ConfigurationProperties(prefix = "olivesmart.imagery")
public class ImageryProperties {

    /** local-archive (orthophotos 0,5 m déjà disponibles) ou copernicus (Sentinel-2, 10 m). */
    private String provider = "local-archive";

    private Copernicus copernicus = new Copernicus();

    /** Images de l'archive locale ; les chemins doivent être autorisés côté worker (OLIVESMART_IMAGE_ROOTS). */
    private List<LocalImage> localArchive = new ArrayList<>();

    @Getter
    @Setter
    public static class Copernicus {
        private String stacUrl = "https://stac.dataspace.copernicus.eu/v1/search";
        private String collection = "sentinel-2-l2a";
        private double maxCloudCover = 20.0;
        private int maxResults = 50;
    }

    @Getter
    @Setter
    public static class LocalImage {
        private String reference;
        private LocalDate date;
        private String path;
    }
}
