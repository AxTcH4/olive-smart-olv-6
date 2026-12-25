package ma.olivesmart.decline_risk_service.infrastructure.persistence;

import ma.olivesmart.decline_risk_service.domain.RiskChronologyEntry;
import org.springframework.data.jpa.repository.JpaRepository;
import org.springframework.data.jpa.repository.Query;
import org.springframework.data.repository.query.Param;

import java.util.List;
import java.util.UUID;

public interface RiskChronologyRepository extends JpaRepository<RiskChronologyEntry, UUID> {

    /** Historique d'un arbre, du plus ancien au plus récent (l'arbre est chargé avec chaque entrée). */
    @Query("""
            select e from RiskChronologyEntry e join fetch e.riskAnalysis r
            where r.treeId = :treeId
            order by e.analysisDate asc, e.recordedAt asc
            """)
    List<RiskChronologyEntry> findHistory(@Param("treeId") UUID treeId);

    boolean existsByRiskAnalysisTreeIdAndAnalysisJobId(UUID treeId, UUID analysisJobId);
}
