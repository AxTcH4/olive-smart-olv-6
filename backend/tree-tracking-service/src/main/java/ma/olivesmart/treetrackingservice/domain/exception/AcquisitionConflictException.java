package ma.olivesmart.treetrackingservice.domain.exception;

public class AcquisitionConflictException extends RuntimeException {
    public AcquisitionConflictException(String message) { super(message); }
}