package ma.olivesmart.analysisservice.domain.exception;

/** Le job est déjà terminé. */
public class AnalysisJobAlreadyFinishedException extends AnalysisException {
    public AnalysisJobAlreadyFinishedException(String message) {
        super("JOB_ALREADY_FINISHED", message);
    }
}
