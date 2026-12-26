package ma.olivesmart.field_inspection_service.integrations;

import java.util.List;

public interface RiskCandidatesClient {
    /** Never null. A candidate lacking treeId or riskAnalysisId raises UpstreamUnavailableException. */
    List<RiskCandidate> listCandidates();
}
