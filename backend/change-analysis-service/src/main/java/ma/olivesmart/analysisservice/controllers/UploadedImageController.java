package ma.olivesmart.analysisservice.controllers;

import ma.olivesmart.analysisservice.dtos.UploadedImageResponse;
import ma.olivesmart.analysisservice.services.UploadedImageService;
import ma.olivesmart.contract.ApiResponse;
import org.springframework.format.annotation.DateTimeFormat;
import org.springframework.http.HttpStatus;
import org.springframework.http.MediaType;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.RestController;
import org.springframework.web.multipart.MultipartFile;

import java.io.IOException;
import java.time.LocalDate;

/** Depot d'une image drone par l'utilisateur : l'emprise de l'image devient la parcelle a analyser. */
@RestController
public class UploadedImageController {

    private final UploadedImageService service;

    public UploadedImageController(UploadedImageService service) {
        this.service = service;
    }

    @PostMapping(value = "/api/tree-changes/imagery", consumes = MediaType.MULTIPART_FORM_DATA_VALUE)
    public ResponseEntity<ApiResponse<UploadedImageResponse>> upload(
            @RequestParam("file") MultipartFile file,
            @RequestParam("acquisitionDate") @DateTimeFormat(iso = DateTimeFormat.ISO.DATE) LocalDate acquisitionDate,
            @RequestParam(value = "gsdCm", defaultValue = "1.7") double gsdCm) throws IOException {
        String name = file.getOriginalFilename() == null ? "image" : file.getOriginalFilename();
        return ResponseEntity.status(HttpStatus.CREATED)
                .body(ApiResponse.success("Image enregistrée", service.register(name, file.getBytes(), acquisitionDate, gsdCm)));
    }
}
