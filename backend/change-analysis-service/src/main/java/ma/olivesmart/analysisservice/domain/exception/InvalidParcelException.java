package ma.olivesmart.analysisservice.domain.exception;

/** La parcelle ne peut pas être analysée (pas de géométrie). */
public class InvalidParcelException extends AnalysisException {
    public InvalidParcelException(String message) {
        super("PARCEL_WITHOUT_GEOMETRY", message);
    }
}
