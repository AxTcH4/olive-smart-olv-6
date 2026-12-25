package ma.olivesmart.decline_risk_service.config;

import lombok.Getter;
import lombok.Setter;
import org.springframework.boot.context.properties.ConfigurationProperties;

/** Communication asynchrone par RabbitMQ (rapport, sections 2.3.4 et 4.3.3). */
@Getter
@Setter
@ConfigurationProperties(prefix = "olivesmart.messaging")
public class MessagingProperties {

    /** true : RiskAssessmentCompleted est publié après chaque évaluation. */
    private boolean enabled = true;

    /** Exchange topic commun aux services : la clé de routage est le type d'événement. */
    private String exchange = "olivesmart.events";
}
