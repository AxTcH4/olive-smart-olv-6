package ma.olivesmart.analysisservice.integrations;

import ma.olivesmart.analysisservice.integrations.dto.RiskAssessmentDTO;
import ma.olivesmart.analysisservice.integrations.dto.RiskEvaluationResultDTO;
import org.springframework.cloud.openfeign.FeignClient;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;

@FeignClient(name = "decline-risk-service")
public interface DeclineRiskClient {

    @PostMapping("/internal/risk-assessments")
    RemoteApiResponse<RiskEvaluationResultDTO> evaluate(@RequestBody RiskAssessmentDTO request);
}
