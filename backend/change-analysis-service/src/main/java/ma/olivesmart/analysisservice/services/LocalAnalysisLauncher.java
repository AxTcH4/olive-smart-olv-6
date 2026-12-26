package ma.olivesmart.analysisservice.services;

import ma.olivesmart.analysisservice.entities.AnalysisJob;
import org.springframework.beans.factory.annotation.Qualifier;
import org.springframework.boot.autoconfigure.condition.ConditionalOnProperty;
import org.springframework.stereotype.Component;

import java.util.Map;
import java.util.concurrent.Executor;

/** Sans RabbitMQ (olivesmart.messaging.enabled=false) : exécution sur le pool de threads du service. */
@Component
@ConditionalOnProperty(prefix = "olivesmart.messaging", name = "enabled", havingValue = "false")
public class LocalAnalysisLauncher implements AnalysisLauncher {

    private final AnalysisOrchestrator orchestrator;
    private final Executor executor;

    public LocalAnalysisLauncher(AnalysisOrchestrator orchestrator, @Qualifier("analysisExecutor") Executor executor) {
        this.orchestrator = orchestrator;
        this.executor = executor;
    }

    @Override
    public void launch(AnalysisJob job, Map<String, Object> parcelGeometry) {
        executor.execute(() -> orchestrator.run(job.getId(), parcelGeometry));
    }
}
