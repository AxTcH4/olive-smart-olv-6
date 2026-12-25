package ma.olivesmart.decline_risk_service.config;

import org.springframework.amqp.core.TopicExchange;
import org.springframework.boot.autoconfigure.condition.ConditionalOnProperty;
import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Configuration;

/**
 * Exchange commun, déclaré à l'identique par chaque service (déclaration idempotente).
 * Les consommateurs (Field Inspection) déclarent et lient leurs propres files.
 */
@Configuration
@ConditionalOnProperty(prefix = "olivesmart.messaging", name = "enabled", havingValue = "true", matchIfMissing = true)
public class RabbitConfig {

    @Bean
    TopicExchange eventsExchange(MessagingProperties properties) {
        return new TopicExchange(properties.getExchange(), true, false);
    }
}
