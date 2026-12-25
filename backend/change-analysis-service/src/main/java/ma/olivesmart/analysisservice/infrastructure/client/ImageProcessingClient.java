package ma.olivesmart.analysisservice.infrastructure.client;

import ma.olivesmart.analysisservice.infrastructure.client.dto.ProcessingJobRequestDTO;
import ma.olivesmart.analysisservice.infrastructure.client.dto.ProcessingResultDTO;
import org.springframework.cloud.openfeign.FeignClient;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;

import java.util.UUID;

/** Image Processing Worker (FastAPI, hors Eureka : URL configurée). */
@FeignClient(name = "image-processing-worker", url = "${olivesmart.workers.url}")
public interface ImageProcessingClient {

    @PostMapping("/processing/jobs/{jobId}")
    RemoteApiResponse<ProcessingResultDTO> process(@PathVariable("jobId") UUID jobId,
                                                   @RequestBody ProcessingJobRequestDTO request);
}
