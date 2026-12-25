package ma.olivesmart.analysisservice.presentation.mapper;

import ma.olivesmart.analysisservice.domain.AnalysisJob;
import ma.olivesmart.analysisservice.domain.ChangeIndicators;
import ma.olivesmart.analysisservice.presentation.dto.AnalysisJobResponse;
import ma.olivesmart.analysisservice.presentation.dto.ChangeIndicatorsDTO;
import org.springframework.stereotype.Component;

@Component
public class AnalysisMapper {

    public AnalysisJobResponse toResponse(AnalysisJob job) {
        return new AnalysisJobResponse(job.getId(), job.getParcelId(), job.getDateFrom(), job.getDateTo(), job.getStatus(),
                job.getCreatedAt(), job.getStartedAt(), job.getCompletedAt(), job.getFailureCode(), job.getStatusMessage(),
                job.getModelVersion());
    }

    public ChangeIndicatorsDTO toDTO(ChangeIndicators indicators) {
        return new ChangeIndicatorsDTO(indicators.getJobId(), indicators.getTreeId(), indicators.getCrownAreaVariation(),
                indicators.getVegetationVariation(), indicators.getChangeScore(), indicators.getComputedAt(),
                indicators.getQualityStatus(), indicators.getReliable());
    }
}
