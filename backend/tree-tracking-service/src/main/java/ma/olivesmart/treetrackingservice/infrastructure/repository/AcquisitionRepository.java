package ma.olivesmart.treetrackingservice.infrastructure.repository;

import ma.olivesmart.treetrackingservice.domain.model.Acquisition;
import org.springframework.data.jpa.repository.JpaRepository;

import java.time.LocalDate;
import java.util.Optional;

public interface AcquisitionRepository extends JpaRepository<Acquisition, Long> {
    boolean existsByParcelIdAndAcquisitionDate(Long parcelId, LocalDate acquisitionDate);
    Optional<Acquisition> findFirstByParcelIdOrderByAcquisitionDateDesc(Long parcelId);
}