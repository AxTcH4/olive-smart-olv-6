package ma.olivesmart.analysisservice.domain.exception;

/** Résultats demandés avant la fin de l'analyse. */
public class AnalysisJobNotCompletedException extends AnalysisException {
    public AnalysisJobNotCompletedException(String message) {
        super("JOB_NOT_COMPLETED", message);
    }
}
