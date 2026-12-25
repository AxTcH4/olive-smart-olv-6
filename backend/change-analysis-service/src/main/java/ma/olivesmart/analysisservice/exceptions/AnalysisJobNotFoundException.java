package ma.olivesmart.analysisservice.exceptions;

/** Job d'analyse inconnu. */
public class AnalysisJobNotFoundException extends AnalysisException {
    public AnalysisJobNotFoundException(String message) {
        super("JOB_NOT_FOUND", message);
    }
}
