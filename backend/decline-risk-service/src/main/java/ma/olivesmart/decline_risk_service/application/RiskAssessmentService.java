package ma.olivesmart.decline_risk_service.application;

import feign.FeignException;
import ma.olivesmart.decline_risk_service.domain.ChangeIndicators;
import ma.olivesmart.decline_risk_service.domain.RiskAnalysis;
import ma.olivesmart.decline_risk_service.domain.RiskChronologyEntry;
import ma.olivesmart.decline_risk_service.domain.RiskRuleEngine;
import ma.olivesmart.decline_risk_service.domain.RiskStatus;
import ma.olivesmart.decline_risk_service.domain.exception.InconsistentTreeReferenceException;
import ma.olivesmart.decline_risk_service.domain.exception.InvalidIndicatorsException;
import ma.olivesmart.decline_risk_service.domain.exception.TreeNotFoundException;
import ma.olivesmart.decline_risk_service.domain.exception.TreeTrackingUnavailableException;
import ma.olivesmart.decline_risk_service.infrastructure.client.RemoteApiResponse;
import ma.olivesmart.decline_risk_service.infrastructure.client.TreeDTO;
import ma.olivesmart.decline_risk_service.infrastructure.client.TreeTrackingClient;
import ma.olivesmart.decline_risk_service.infrastructure.persistence.RiskAnalysisRepository;
import ma.olivesmart.decline_risk_service.infrastructure.persistence.RiskChronologyRepository;
import org.springframework.data.domain.PageRequest;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

import java.time.Instant;
import java.time.LocalDate;
import java.util.ArrayList;
import java.util.EnumSet;
import java.util.HashSet;
import java.util.List;
import java.util.UUID;

/** Cas d'utilisation du Decline Risk Service : évaluer une analyse (UC-04), consulter les risques. */
@Service
public class RiskAssessmentService {

    private final RiskAnalysisRepository riskAnalysisRepository;
    private final RiskChronologyRepository riskChronologyRepository;
    private final RiskRuleEngine riskRuleEngine;
    private final TreeTrackingClient treeTrackingClient;

    public RiskAssessmentService(RiskAnalysisRepository riskAnalysisRepository,
                                 RiskChronologyRepository riskChronologyRepository,
                                 RiskRuleEngine riskRuleEngine,
                                 TreeTrackingClient treeTrackingClient) {
        this.riskAnalysisRepository = riskAnalysisRepository;
        this.riskChronologyRepository = riskChronologyRepository;
        this.riskRuleEngine = riskRuleEngine;
        this.treeTrackingClient = treeTrackingClient;
    }

    @Transactional
    public RiskEvaluation evaluate(RiskAssessmentCommand command) {
        LocalDate analysisDate = command.analysisDate() != null ? command.analysisDate() : LocalDate.now();
        Instant now = Instant.now();
        List<RiskAnalysis> evaluated = new ArrayList<>();
        List<RiskEvaluation.SkippedTree> skipped = new ArrayList<>();
        var seen = new HashSet<UUID>();
        for (ChangeIndicators indicators : command.indicators()) {
            if (!seen.add(indicators.treeId())) {
                throw new InvalidIndicatorsException("L'arbre " + indicators.treeId() + " apparaît deux fois dans la demande.");
            }
        }

        for (ChangeIndicators indicators : command.indicators()) {
            UUID treeId = indicators.treeId();
            if (!indicators.reliable()) {
                // un garde-fou du modèle bloque la décision : on n'invente pas de niveau de risque
                skipped.add(new RiskEvaluation.SkippedTree(treeId, "UNRELIABLE_" + indicators.qualityStatus()));
                continue;
            }
            if (riskChronologyRepository.existsByRiskAnalysisTreeIdAndAnalysisJobId(treeId, command.analysisJobId())) {
                skipped.add(new RiskEvaluation.SkippedTree(treeId, "ALREADY_EVALUATED"));
                continue;
            }
            TreeDTO tree = fetchTree(treeId);
            if (command.parcelId() != null && tree.parcelId() != null && !command.parcelId().equals(tree.parcelId())) {
                throw new InconsistentTreeReferenceException(treeId, tree.parcelId(), command.parcelId());
            }
            RiskAnalysis analysis = riskAnalysisRepository.findByTreeId(treeId).orElseGet(RiskAnalysis::new);
            List<RiskStatus> previous = analysis.getChronology().stream().map(RiskChronologyEntry::getStatus).toList();

            double score = riskRuleEngine.computeDeclineScore(indicators, analysisDate);
            RiskStatus status = riskRuleEngine.classify(score, previous);

            analysis.setTreeId(treeId);
            analysis.setAnalysisJobId(command.analysisJobId());
            analysis.setParcelId(command.parcelId() != null ? command.parcelId() : tree.parcelId());
            analysis.setRepresentativeLatitude(tree.representativeLatitude());
            analysis.setRepresentativeLongitude(tree.representativeLongitude());
            analysis.setDeclineScore(score);
            analysis.setStatus(status);
            analysis.setEvaluatedAt(now);

            RiskChronologyEntry entry = new RiskChronologyEntry();
            entry.setAnalysisJobId(command.analysisJobId());
            entry.setAnalysisDate(analysisDate);
            entry.setDeclineScore(score);
            entry.setStatus(status);
            entry.setRecordedAt(now);
            analysis.addChronologyEntry(entry);

            evaluated.add(riskAnalysisRepository.save(analysis));
        }
        return new RiskEvaluation(command.analysisJobId(), evaluated, skipped);
    }

    @Transactional(readOnly = true)
    public List<RiskChronologyEntry> treeHistory(UUID treeId) {
        return riskChronologyRepository.findHistory(treeId);
    }

    @Transactional(readOnly = true)
    public List<RiskAnalysis> parcelRisks(UUID parcelId) {
        return riskAnalysisRepository.findByParcelIdOrderByDeclineScoreDesc(parcelId);
    }

    @Transactional(readOnly = true)
    public List<RiskAnalysis> inspectionCandidates(UUID parcelId, int limit) {
        return riskAnalysisRepository.findCandidates(EnumSet.of(RiskStatus.HIGH_RISK, RiskStatus.INSPECTION_REQUIRED),
                parcelId, PageRequest.of(0, limit));
    }

    /** Données de l'arbre nécessaires à l'évaluation (rapport, figure 16, étape 7). */
    private TreeDTO fetchTree(UUID treeId) {
        RemoteApiResponse<TreeDTO> response;
        try {
            response = treeTrackingClient.getTree(treeId);
        } catch (FeignException.NotFound e) {
            throw new TreeNotFoundException(treeId);
        } catch (FeignException e) {
            throw new TreeTrackingUnavailableException("tree-tracking-service indisponible (HTTP " + e.status() + ").");
        } catch (RuntimeException e) {
            throw new TreeTrackingUnavailableException("tree-tracking-service injoignable.");
        }
        if (response == null || response.data() == null) {
            throw new TreeNotFoundException(treeId);
        }
        return response.data();
    }
}
