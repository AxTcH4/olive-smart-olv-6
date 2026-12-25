package ma.olivesmart.field_inspection_service.repositories;

import ma.olivesmart.field_inspection_service.entities.InspectionPhoto;
import java.util.UUID;
import org.springframework.data.jpa.repository.JpaRepository;

public interface InspectionPhotoRepository extends JpaRepository<InspectionPhoto, UUID> {}
