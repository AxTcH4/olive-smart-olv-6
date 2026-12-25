package ma.olivesmart.analysisservice.domain.exception;

/** user-service ne répond pas. */
public class UserServiceUnavailableException extends AnalysisException {
    public UserServiceUnavailableException(String message) {
        super("USER_SERVICE_UNAVAILABLE", message);
    }
}
