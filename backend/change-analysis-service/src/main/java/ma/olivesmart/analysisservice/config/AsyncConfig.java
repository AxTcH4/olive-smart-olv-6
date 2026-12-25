package ma.olivesmart.analysisservice.config;

import org.springframework.boot.context.properties.EnableConfigurationProperties;
import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Configuration;
import org.springframework.scheduling.concurrent.ThreadPoolTaskExecutor;

import java.util.concurrent.Executor;

/**
 * Les analyses longues s'exécutent hors du thread de la requête HTTP (rapport, section 4.3.1).
 * L'exécuteur sert au mode sans broker (LocalAnalysisLauncher).
 */
@Configuration
@EnableConfigurationProperties({ImageryProperties.class, AnalysisProperties.class, MessagingProperties.class})
public class AsyncConfig {

    @Bean(name = "analysisExecutor")
    public Executor analysisExecutor(AnalysisProperties properties) {
        ThreadPoolTaskExecutor executor = new ThreadPoolTaskExecutor();
        executor.setCorePoolSize(properties.getConcurrentJobs());
        executor.setMaxPoolSize(properties.getConcurrentJobs());
        executor.setQueueCapacity(properties.getQueueCapacity());
        executor.setThreadNamePrefix("analysis-");
        executor.initialize();
        return executor;
    }
}
