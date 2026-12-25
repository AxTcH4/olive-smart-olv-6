package ma.olivesmart.decline_risk_service.domain.exception;

/** Rapport, UC-04 : indicateurs incomplets ou incohérents dans la demande. */
public class InvalidIndicatorsException extends RuntimeException {
    public InvalidIndicatorsException(String message) {
        super(message);
    }
}
