package ma.olivesmart.analysisservice.infrastructure.client;

import ma.olivesmart.analysisservice.infrastructure.client.dto.ChangeDetectionRequestDTO;
import ma.olivesmart.analysisservice.infrastructure.client.dto.ChangeDetectionResultDTO;
import org.springframework.cloud.openfeign.FeignClient;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;

/** Change Detection Worker (FastAPI, hors Eureka : URL configurée). */
@FeignClient(name = "change-detection-worker", url = "${olivesmart.workers.url}")
public interface ChangeDetectionClient {

    @PostMapping("/change-detection/jobs")
    RemoteApiResponse<ChangeDetectionResultDTO> detect(@RequestBody ChangeDetectionRequestDTO request);
}
