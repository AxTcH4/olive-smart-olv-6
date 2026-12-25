package ma.olivesmart.field_inspection_service.repositories;

import ma.olivesmart.field_inspection_service.entities.TreeInspection;
import java.util.List;
import java.util.UUID;
import org.springframework.data.jpa.repository.EntityGraph;
import org.springframework.data.jpa.repository.JpaRepository;
import org.springframework.data.jpa.repository.JpaSpecificationExecutor;

public interface InspectionRepository extends JpaRepository<TreeInspection, UUID>, JpaSpecificationExecutor<TreeInspection> {

    @EntityGraph(attributePaths = "photos")
    List<TreeInspection> findByTreeIdOrderByInspectedAtDesc(UUID treeId);
}
