package ma.olivesmart.treetrackingservice.infrastructure.repository;

import ma.olivesmart.treetrackingservice.domain.model.TreeCorrespondence;
import org.springframework.data.jpa.repository.JpaRepository;

public interface TreeCorrespondenceRepository extends JpaRepository<TreeCorrespondence, Long> {
}