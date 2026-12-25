package ma.olivesmart.field_inspection_service.repositories;

import ma.olivesmart.field_inspection_service.entities.InspectionMission;
import java.util.UUID;
import org.springframework.data.jpa.repository.JpaRepository;

public interface MissionRepository extends JpaRepository<InspectionMission, UUID> {}
