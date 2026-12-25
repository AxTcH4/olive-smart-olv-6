package ma.olivesmart.analysisservice.mappers;

import ma.olivesmart.analysisservice.entities.AnalysisJob;
import ma.olivesmart.analysisservice.entities.ChangeIndicators;
import ma.olivesmart.analysisservice.dtos.AnalysisJobResponse;
import ma.olivesmart.analysisservice.dtos.ChangeIndicatorsDTO;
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
