package ma.olivesmart.analysisservice.services;

import ma.olivesmart.analysisservice.dtos.UploadedImageResponse;
import ma.olivesmart.analysisservice.entities.UploadedImage;
import ma.olivesmart.analysisservice.integrations.ImageProcessingClient;
import ma.olivesmart.analysisservice.integrations.RemoteCalls;
import ma.olivesmart.analysisservice.integrations.dto.UploadedImageResultDTO;
import ma.olivesmart.analysisservice.repositories.UploadedImageRepository;
import org.springframework.stereotype.Service;
import tools.jackson.databind.ObjectMapper;

import java.time.LocalDate;
import java.util.List;
import java.util.Map;

/** Enregistre une image fournie par l'utilisateur : le worker la georeference, le service garde sa reference et son emprise. */
@Service
public class UploadedImageService {

    private final ImageProcessingClient worker;
    private final RemoteCalls remoteCalls;
    private final UploadedImageRepository repository;
    private final ObjectMapper objectMapper;

    public UploadedImageService(ImageProcessingClient worker, RemoteCalls remoteCalls, UploadedImageRepository repository,
                                ObjectMapper objectMapper) {
        this.worker = worker;
        this.remoteCalls = remoteCalls;
        this.repository = repository;
        this.objectMapper = objectMapper;
    }

    public UploadedImageResponse register(String filename, byte[] content, LocalDate date, double gsdCm) {
        UploadedImageResultDTO stored = remoteCalls.data("IMAGE_PROCESSING", () -> worker.uploadImage(filename, gsdCm, content));
        double[] box = bbox(stored.footprint());
        UploadedImage image = new UploadedImage();
        image.setAcquisitionDate(date);
        image.setImageReference(stored.imageReference());
        image.setSourceReference(filename);
        image.setFootprintJson(objectMapper.writeValueAsString(stored.footprint()));
        image.setMinLon(box[0]);
        image.setMinLat(box[1]);
        image.setMaxLon(box[2]);
        image.setMaxLat(box[3]);
        image.setGsdM(stored.gsdM());
        image.setGeoreferencing(stored.georeferencing());
        UploadedImage saved = repository.save(image);
        return new UploadedImageResponse(saved.getId(), saved.getAcquisitionDate(), stored.footprint(), stored.gsdM(),
                stored.georeferencing());
    }

    /** Boite englobante [minLon, minLat, maxLon, maxLat] d'un Polygon GeoJSON. */
    @SuppressWarnings("unchecked")
    public static double[] bbox(Map<String, Object> polygon) {
        double[] b = {Double.MAX_VALUE, Double.MAX_VALUE, -Double.MAX_VALUE, -Double.MAX_VALUE};
        List<List<List<Number>>> rings = (List<List<List<Number>>>) polygon.get("coordinates");
        for (List<Number> p : rings.get(0)) {
            b[0] = Math.min(b[0], p.get(0).doubleValue());
            b[1] = Math.min(b[1], p.get(1).doubleValue());
            b[2] = Math.max(b[2], p.get(0).doubleValue());
            b[3] = Math.max(b[3], p.get(1).doubleValue());
        }
        return b;
    }
}
