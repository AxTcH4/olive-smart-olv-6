package ma.olivesmart.analysisservice.infrastructure.config;

import lombok.Getter;
import lombok.Setter;
import org.springframework.boot.context.properties.ConfigurationProperties;

/** Exécution des analyses (préfixe olivesmart.analysis). */
@Getter
@Setter
@ConfigurationProperties(prefix = "olivesmart.analysis")
public class AnalysisProperties {

    /** Analyses exécutées en même temps ; le traitement d'image est coûteux (BNF3). */
    private int concurrentJobs = 2;

    /** Analyses en attente au-delà desquelles une nouvelle demande est refusée. */
    private int queueCapacity = 50;
}
