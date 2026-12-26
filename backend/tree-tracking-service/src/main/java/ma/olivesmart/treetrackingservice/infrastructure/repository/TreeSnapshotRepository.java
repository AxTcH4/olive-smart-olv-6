package ma.olivesmart.treetrackingservice.infrastructure.repository;

import ma.olivesmart.treetrackingservice.domain.model.TreeSnapshot;
import org.springframework.data.jpa.repository.JpaRepository;
import java.util.Optional;
import java.util.UUID;

import java.util.List;

public interface TreeSnapshotRepository extends JpaRepository<TreeSnapshot, Long> {
    List<TreeSnapshot> findByTreeTreeIdOrderByAcquisitionAcquisitionDateDesc(String treeId);
    /** Snapshots of the parcels registered with a UUID reference (Change Analysis contract). */
    List<TreeSnapshot> findByAcquisitionParcelRefOrderByAcquisitionAcquisitionDateAsc(UUID parcelRef);
    Optional<TreeSnapshot> findFirstByTreeTreeIdOrderByAcquisitionAcquisitionDateDesc(String treeId);
}