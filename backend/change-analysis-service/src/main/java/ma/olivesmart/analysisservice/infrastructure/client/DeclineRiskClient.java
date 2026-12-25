package ma.olivesmart.analysisservice.infrastructure.client;

import ma.olivesmart.analysisservice.infrastructure.client.dto.RiskAssessmentRequestDTO;
import ma.olivesmart.analysisservice.infrastructure.client.dto.RiskEvaluationResultDTO;
import org.springframework.cloud.openfeign.FeignClient;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;

@FeignClient(name = "decline-risk-service")
public interface DeclineRiskClient {

    @PostMapping("/internal/risk-assessments")
    RemoteApiResponse<RiskEvaluationResultDTO> evaluate(@RequestBody RiskAssessmentRequestDTO request);
}
