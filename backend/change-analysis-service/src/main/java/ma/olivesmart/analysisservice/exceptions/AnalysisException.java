package ma.olivesmart.analysisservice.exceptions;

/** Exception métier du Change Analysis Service, avec un code d'erreur stable renvoyé au client. */
public abstract class AnalysisException extends RuntimeException {

    private final String code;

    protected AnalysisException(String code, String message) {
        super(message);
        this.code = code;
    }

    public String getCode() {
        return code;
    }
}
