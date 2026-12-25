package ma.olivesmart.analysisservice.exceptions;

/** RabbitMQ ne répond pas : la demande d'analyse n'a pas pu être publiée. */
public class MessageBrokerUnavailableException extends AnalysisException {
    public MessageBrokerUnavailableException(String message) {
        super("MESSAGE_BROKER_UNAVAILABLE", message);
    }
}
