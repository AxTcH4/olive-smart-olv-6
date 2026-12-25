package ma.olivesmart.decline_risk_service.domain.exception;

/** tree-tracking-service ne répond pas : l'évaluation est abandonnée, rien n'est enregistré. */
public class TreeTrackingUnavailableException extends RuntimeException {
    public TreeTrackingUnavailableException(String message) {
        super(message);
    }
}
