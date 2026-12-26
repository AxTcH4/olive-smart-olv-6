package ma.olivesmart.treetrackingservice.domain.exception;

public class AcquisitionNotFoundException extends RuntimeException {
    public AcquisitionNotFoundException() { super("Acquisition not found"); }
}
