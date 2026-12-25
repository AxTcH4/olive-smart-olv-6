package ma.olivesmart.analysisservice.domain.exception;

/** Une analyse de la même parcelle et de la même période est déjà en cours. */
public class AnalysisJobAlreadyRunningException extends AnalysisException {
    public AnalysisJobAlreadyRunningException(String message) {
        super("JOB_ALREADY_RUNNING", message);
    }
}
