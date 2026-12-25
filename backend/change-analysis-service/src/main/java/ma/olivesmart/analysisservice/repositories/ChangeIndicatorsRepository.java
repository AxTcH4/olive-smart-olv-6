package ma.olivesmart.analysisservice.repositories;

import ma.olivesmart.analysisservice.entities.ChangeIndicators;
import org.springframework.data.jpa.repository.JpaRepository;

import java.util.List;
import java.util.UUID;

public interface ChangeIndicatorsRepository extends JpaRepository<ChangeIndicators, UUID> {

    List<ChangeIndicators> findByJobIdOrderByChangeScoreDesc(UUID jobId);
}
