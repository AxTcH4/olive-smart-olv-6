package ma.olivesmart.analysisservice.domain.exception;

/** Job d'analyse inconnu. */
public class AnalysisJobNotFoundException extends AnalysisException {
    public AnalysisJobNotFoundException(String message) {
        super("JOB_NOT_FOUND", message);
    }
}
