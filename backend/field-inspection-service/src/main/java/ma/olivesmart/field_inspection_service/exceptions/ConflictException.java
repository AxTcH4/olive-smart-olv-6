package ma.olivesmart.field_inspection_service.exceptions;

/** Mapped to 409. Nothing raises it: no documented endpoint can verify a riskAnalysisId. */
public class ConflictException extends RuntimeException {
    public ConflictException(String message) { super(message); }
}
