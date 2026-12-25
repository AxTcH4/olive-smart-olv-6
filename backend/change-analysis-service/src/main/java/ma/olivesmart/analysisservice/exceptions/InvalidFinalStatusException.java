package ma.olivesmart.analysisservice.exceptions;

/** Statut final demandé autre que COMPLETED ou FAILED. */
public class InvalidFinalStatusException extends AnalysisException {
    public InvalidFinalStatusException(String message) {
        super("INVALID_STATUS", message);
    }
}
