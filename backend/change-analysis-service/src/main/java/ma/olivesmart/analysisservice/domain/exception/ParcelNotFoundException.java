package ma.olivesmart.analysisservice.domain.exception;

/** Parcelle inconnue de user-service. */
public class ParcelNotFoundException extends AnalysisException {
    public ParcelNotFoundException(String message) {
        super("PARCEL_NOT_FOUND", message);
    }
}
