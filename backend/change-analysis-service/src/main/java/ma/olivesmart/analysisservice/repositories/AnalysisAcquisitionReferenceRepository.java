package ma.olivesmart.analysisservice.repositories;

import ma.olivesmart.analysisservice.entities.AnalysisAcquisitionReference;
import org.springframework.data.jpa.repository.JpaRepository;

import java.util.List;
import java.util.UUID;

public interface AnalysisAcquisitionReferenceRepository extends JpaRepository<AnalysisAcquisitionReference, UUID> {

    List<AnalysisAcquisitionReference> findByJobId(UUID jobId);
}
