package ma.olivesmart.field_inspection_service.exceptions;

/** The authenticated token carries no usable user identity (missing or non-UUID subject). */
public class InvalidIdentityException extends RuntimeException {
    public InvalidIdentityException(String message) { super(message); }
}
