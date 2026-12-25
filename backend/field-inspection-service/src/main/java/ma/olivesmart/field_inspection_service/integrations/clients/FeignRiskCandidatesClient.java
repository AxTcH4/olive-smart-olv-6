package ma.olivesmart.field_inspection_service.integrations.clients;

import ma.olivesmart.field_inspection_service.exceptions.UpstreamUnavailableException;
import ma.olivesmart.field_inspection_service.integrations.RiskCandidate;
import ma.olivesmart.field_inspection_service.integrations.RiskCandidatesClient;
import java.util.List;
import org.springframework.stereotype.Component;

@Component
public class FeignRiskCandidatesClient implements RiskCandidatesClient {

    private final RiskCandidatesFeignApi api;

    public FeignRiskCandidatesClient(RiskCandidatesFeignApi api) {
        this.api = api;
    }

    @Override
    public List<RiskCandidate> listCandidates() {
        List<RiskCandidate> result;
        try {
            result = api.candidates();
        } catch (RuntimeException e) {
            throw new UpstreamUnavailableException("Decline Risk is unavailable", e);
        }
        if (result == null) return List.of();
        for (RiskCandidate c : result) {
            if (c == null || c.treeId() == null || c.riskAnalysisId() == null) {
                throw new UpstreamUnavailableException(
                        "Decline Risk candidate does not match the assumed contract (treeId, riskAnalysisId)", null);
            }
        }
        return List.copyOf(result);
    }
}
