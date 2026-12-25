package ma.olivesmart.analysisservice.infrastructure.persistence;

import ma.olivesmart.analysisservice.domain.AnalysisJob;
import ma.olivesmart.analysisservice.domain.AnalysisStatus;
import org.springframework.data.jpa.repository.JpaRepository;
import org.springframework.data.jpa.repository.Query;
import org.springframework.data.repository.query.Param;

import java.time.LocalDate;
import java.util.Collection;
import java.util.List;
import java.util.UUID;

public interface AnalysisJobRepository extends JpaRepository<AnalysisJob, UUID> {

    @Query("""
            select j from AnalysisJob j
            where (:parcelId is null or j.parcelId = :parcelId) and (:status is null or j.status = :status)
            order by j.createdAt desc
            """)
    List<AnalysisJob> search(@Param("parcelId") UUID parcelId, @Param("status") AnalysisStatus status);

    List<AnalysisJob> findByStatusIn(Collection<AnalysisStatus> statuses);

    boolean existsByParcelIdAndDateFromAndDateToAndStatusIn(UUID parcelId, LocalDate dateFrom, LocalDate dateTo,
                                                             Collection<AnalysisStatus> statuses);
}
