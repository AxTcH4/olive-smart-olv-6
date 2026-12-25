package ma.olivesmart.treetrackingservice.infrastructure.repository;

import ma.olivesmart.treetrackingservice.domain.model.TreeSnapshot;
import org.springframework.data.jpa.repository.JpaRepository;

import java.util.List;

public interface TreeSnapshotRepository extends JpaRepository<TreeSnapshot, Long> {
    List<TreeSnapshot> findByTreeTreeIdOrderByAcquisitionAcquisitionDateDesc(String treeId);
}