package ma.olivesmart.analysisservice.exceptions;

/** dateFrom postérieure à dateTo. */
public class InvalidAnalysisPeriodException extends AnalysisException {
    public InvalidAnalysisPeriodException(String message) {
        super("INVALID_PERIOD", message);
    }
}
