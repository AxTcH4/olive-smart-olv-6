package ma.olivesmart.analysisservice.domain.exception;

/** Échec d'une étape de l'analyse : le job passe en FAILED avec ce code. */
public class AnalysisFailureException extends RuntimeException {

    private final String failureCode;

    public AnalysisFailureException(String failureCode, String message) {
        super(message);
        this.failureCode = failureCode;
    }

    public String getFailureCode() {
        return failureCode;
    }
}
