package ma.olivesmart.analysisservice.config;

import lombok.Getter;
import lombok.Setter;
import org.springframework.boot.context.properties.ConfigurationProperties;

/**
 * Communication asynchrone par RabbitMQ (rapport, sections 2.3.4 et 4.3.3).
 * Sans broker (enabled=false), l'analyse est lancée sur un exécuteur local : même cycle de vie du job.
 */
@Getter
@Setter
@ConfigurationProperties(prefix = "olivesmart.messaging")
public class MessagingProperties {

    /** true : la demande d'analyse passe par RabbitMQ (événement AnalysisRequested). */
    private boolean enabled = true;

    /** Exchange topic commun aux services : la clé de routage est le type d'événement. */
    private String exchange = "olivesmart.events";

    /** Exchange des messages non traités (rapport, section 2.3.5). */
    private String deadLetterExchange = "olivesmart.events.dlx";

    /** File consommée par l'orchestrateur d'analyse. */
    private String analysisRequestedQueue = "change-analysis.analysis-requested";
}
