package ma.olivesmart.analysisservice.integrations.messaging;

import ma.olivesmart.analysisservice.config.MessagingProperties;
import org.springframework.amqp.core.Message;
import org.springframework.amqp.core.MessageBuilder;
import org.springframework.amqp.core.MessageDeliveryMode;
import org.springframework.amqp.core.MessageProperties;
import org.springframework.amqp.rabbit.core.RabbitTemplate;
import org.springframework.boot.autoconfigure.condition.ConditionalOnProperty;
import org.springframework.stereotype.Component;
import tools.jackson.databind.json.JsonMapper;

/** Publie un événement JSON persistant sur l'exchange commun, avec le type d'événement comme clé de routage. */
@Component
@ConditionalOnProperty(prefix = "olivesmart.messaging", name = "enabled", havingValue = "true", matchIfMissing = true)
public class EventPublisher {

    private final RabbitTemplate rabbitTemplate;
    private final JsonMapper jsonMapper;
    private final MessagingProperties properties;

    public EventPublisher(RabbitTemplate rabbitTemplate, JsonMapper jsonMapper, MessagingProperties properties) {
        this.rabbitTemplate = rabbitTemplate;
        this.jsonMapper = jsonMapper;
        this.properties = properties;
    }

    public void publish(IntegrationEvent<?> event) {
        Message message = MessageBuilder.withBody(jsonMapper.writeValueAsBytes(event))
                .setContentType(MessageProperties.CONTENT_TYPE_JSON)
                .setContentEncoding("UTF-8")
                .setMessageId(event.eventId().toString())
                .setCorrelationId(event.correlationId().toString())
                .setType(event.eventType())
                .setDeliveryMode(MessageDeliveryMode.PERSISTENT)
                .build();
        rabbitTemplate.send(properties.getExchange(), event.eventType(), message);
    }
}
