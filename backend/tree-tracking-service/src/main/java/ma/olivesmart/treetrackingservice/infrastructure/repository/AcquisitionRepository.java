package ma.olivesmart.treetrackingservice.infrastructure.repository;

import ma.olivesmart.treetrackingservice.domain.model.Acquisition;
import org.springframework.data.jpa.repository.JpaRepository;
import java.util.UUID;

import java.time.LocalDate;
import java.util.Optional;

public interface AcquisitionRepository extends JpaRepository<Acquisition, Long> {
    boolean existsByParcelIdAndAcquisitionDate(Long parcelId, LocalDate acquisitionDate);
    Optional<Acquisition> findFirstByParcelIdOrderByAcquisitionDateDesc(Long parcelId);
    Optional<Acquisition> findByExternalId(UUID externalId);
    boolean existsByParcelRef(UUID parcelRef);
    boolean existsByParcelRefAndAcquisitionDate(UUID parcelRef, LocalDate acquisitionDate);
    Optional<Acquisition> findFirstByParcelRefOrderByAcquisitionDateDesc(UUID parcelRef);
}