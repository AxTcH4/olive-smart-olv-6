package ma.olivesmart.analysisservice.integrations;

import ma.olivesmart.analysisservice.integrations.dto.ProcessingJobRequestDTO;
import ma.olivesmart.analysisservice.integrations.dto.ProcessingResultDTO;
import org.springframework.cloud.openfeign.FeignClient;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestParam;

import java.util.UUID;

/** Image Processing Worker (FastAPI, hors Eureka : URL configurée). */
@FeignClient(name = "image-processing-worker", url = "${olivesmart.workers.url}")
public interface ImageProcessingClient {

    @PostMapping("/processing/jobs/{jobId}")
    RemoteApiResponse<ProcessingResultDTO> process(@PathVariable("jobId") UUID jobId,
                                                   @RequestBody ProcessingJobRequestDTO request);

    /** Enregistre une image fournie par l'utilisateur (octets bruts) : georeferencement et emprise. */
    @PostMapping(value = "/processing/images", consumes = "application/octet-stream")
    RemoteApiResponse<ma.olivesmart.analysisservice.integrations.dto.UploadedImageResultDTO> uploadImage(
            @RequestParam("filename") String filename, @RequestParam("gsdCm") double gsdCm, @RequestBody byte[] content);
}
