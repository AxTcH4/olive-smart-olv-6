package ma.olivesmart.treetrackingservice.infrastructure.repository;

import ma.olivesmart.treetrackingservice.domain.model.TreeObservation;
import org.springframework.data.jpa.repository.JpaRepository;

public interface TreeObservationRepository extends JpaRepository<TreeObservation, Long> {
}