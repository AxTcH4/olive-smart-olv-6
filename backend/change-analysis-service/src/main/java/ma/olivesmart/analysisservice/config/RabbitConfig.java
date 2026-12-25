package ma.olivesmart.analysisservice.config;

import ma.olivesmart.analysisservice.integrations.messaging.IntegrationEvent;
import org.springframework.amqp.core.Binding;
import org.springframework.amqp.core.BindingBuilder;
import org.springframework.amqp.core.DirectExchange;
import org.springframework.amqp.core.Queue;
import org.springframework.amqp.core.QueueBuilder;
import org.springframework.amqp.core.TopicExchange;
import org.springframework.boot.autoconfigure.condition.ConditionalOnProperty;
import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Configuration;

/**
 * Exchange, file et file des messages non traités. Les déclarations sont idempotentes :
 * chaque service déclare l'exchange commun à l'identique.
 */
@Configuration
@ConditionalOnProperty(prefix = "olivesmart.messaging", name = "enabled", havingValue = "true", matchIfMissing = true)
public class RabbitConfig {

    @Bean
    TopicExchange eventsExchange(MessagingProperties properties) {
        return new TopicExchange(properties.getExchange(), true, false);
    }

    @Bean
    DirectExchange deadLetterExchange(MessagingProperties properties) {
        return new DirectExchange(properties.getDeadLetterExchange(), true, false);
    }

    @Bean
    Queue analysisRequestedQueue(MessagingProperties properties) {
        return QueueBuilder.durable(properties.getAnalysisRequestedQueue())
                .deadLetterExchange(properties.getDeadLetterExchange())
                .deadLetterRoutingKey(properties.getAnalysisRequestedQueue())
                .build();
    }

    @Bean
    Queue analysisRequestedDeadLetterQueue(MessagingProperties properties) {
        return QueueBuilder.durable(properties.getAnalysisRequestedQueue() + ".dlq").build();
    }

    @Bean
    Binding analysisRequestedBinding(Queue analysisRequestedQueue, TopicExchange eventsExchange) {
        return BindingBuilder.bind(analysisRequestedQueue).to(eventsExchange).with(IntegrationEvent.ANALYSIS_REQUESTED);
    }

    @Bean
    Binding analysisRequestedDeadLetterBinding(Queue analysisRequestedDeadLetterQueue, DirectExchange deadLetterExchange,
                                               MessagingProperties properties) {
        return BindingBuilder.bind(analysisRequestedDeadLetterQueue).to(deadLetterExchange)
                .with(properties.getAnalysisRequestedQueue());
    }
}
