package ma.olivesmart.analysisservice.exceptions;

/** Le job est déjà terminé. */
public class AnalysisJobAlreadyFinishedException extends AnalysisException {
    public AnalysisJobAlreadyFinishedException(String message) {
        super("JOB_ALREADY_FINISHED", message);
    }
}
