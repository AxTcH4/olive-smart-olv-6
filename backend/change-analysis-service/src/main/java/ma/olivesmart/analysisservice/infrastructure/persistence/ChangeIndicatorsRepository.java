package ma.olivesmart.analysisservice.infrastructure.persistence;

import ma.olivesmart.analysisservice.domain.ChangeIndicators;
import org.springframework.data.jpa.repository.JpaRepository;

import java.util.List;
import java.util.UUID;

public interface ChangeIndicatorsRepository extends JpaRepository<ChangeIndicators, UUID> {

    List<ChangeIndicators> findByJobIdOrderByChangeScoreDesc(UUID jobId);
}
