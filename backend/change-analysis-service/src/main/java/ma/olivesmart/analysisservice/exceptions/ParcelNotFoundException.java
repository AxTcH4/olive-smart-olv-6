package ma.olivesmart.analysisservice.exceptions;

/** Parcelle inconnue de user-service. */
public class ParcelNotFoundException extends AnalysisException {
    public ParcelNotFoundException(String message) {
        super("PARCEL_NOT_FOUND", message);
    }
}
