package ma.olivesmart.treetrackingservice.infrastructure.repository;

import ma.olivesmart.treetrackingservice.domain.model.TreeObservation;
import org.springframework.data.jpa.repository.JpaRepository;
import java.util.UUID;

public interface TreeObservationRepository extends JpaRepository<TreeObservation, Long> {
    boolean existsByAcquisitionId(Long acquisitionId);
    boolean existsByExternalId(UUID externalId);
}