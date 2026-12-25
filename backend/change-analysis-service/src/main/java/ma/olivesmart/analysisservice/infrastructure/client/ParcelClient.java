package ma.olivesmart.analysisservice.infrastructure.client;

import ma.olivesmart.analysisservice.infrastructure.client.dto.ParcelDTO;
import org.springframework.cloud.openfeign.FeignClient;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;

import java.util.UUID;

/**
 * Lecture de la parcelle et de sa géométrie dans user-service.
 * Le rapport laisse les endpoints parcelles « à préciser » (section 5.2.1) : chemin à confirmer avec Dev A.
 */
@FeignClient(name = "user-service", contextId = "parcelClient", primary = false)
public interface ParcelClient {

    @GetMapping("/api/parcels/{parcelId}")
    RemoteApiResponse<ParcelDTO> getParcel(@PathVariable("parcelId") UUID parcelId);
}
