package ma.olivesmart.decline_risk_service.infrastructure.persistence;

import ma.olivesmart.decline_risk_service.domain.RiskAnalysis;
import ma.olivesmart.decline_risk_service.domain.RiskStatus;
import org.springframework.data.domain.Pageable;
import org.springframework.data.jpa.repository.JpaRepository;
import org.springframework.data.jpa.repository.Query;
import org.springframework.data.repository.query.Param;

import java.util.Collection;
import java.util.List;
import java.util.Optional;
import java.util.UUID;

public interface RiskAnalysisRepository extends JpaRepository<RiskAnalysis, UUID> {

    Optional<RiskAnalysis> findByTreeId(UUID treeId);

    List<RiskAnalysis> findByParcelIdOrderByDeclineScoreDesc(UUID parcelId);

    /** Arbres à inspecter : INSPECTION_REQUIRED d'abord, puis par score décroissant. */
    @Query("""
            select r from RiskAnalysis r
            where r.status in :statuses and (:parcelId is null or r.parcelId = :parcelId)
            order by case when r.status = ma.olivesmart.decline_risk_service.domain.RiskStatus.INSPECTION_REQUIRED
                          then 0 else 1 end, r.declineScore desc
            """)
    List<RiskAnalysis> findCandidates(@Param("statuses") Collection<RiskStatus> statuses,
                                      @Param("parcelId") UUID parcelId,
                                      Pageable pageable);
}
