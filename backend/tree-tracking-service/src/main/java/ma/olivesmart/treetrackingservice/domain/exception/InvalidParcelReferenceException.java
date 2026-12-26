package ma.olivesmart.treetrackingservice.domain.exception;

public class InvalidParcelReferenceException extends RuntimeException {
    public InvalidParcelReferenceException() { super("Parcel reference must be a UUID or a number"); }
}
