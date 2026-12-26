package ma.olivesmart.analysisservice.repositories;

import ma.olivesmart.analysisservice.entities.UploadedImage;
import org.springframework.data.jpa.repository.JpaRepository;

import java.time.LocalDate;
import java.util.List;
import java.util.UUID;

public interface UploadedImageRepository extends JpaRepository<UploadedImage, UUID> {

    List<UploadedImage> findByAcquisitionDateBetweenOrderByAcquisitionDate(LocalDate from, LocalDate to);
}
