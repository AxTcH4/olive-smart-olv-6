package ma.olivesmart.field_inspection_service.exceptions;

public class UpstreamUnavailableException extends RuntimeException {
    public UpstreamUnavailableException(String message, Throwable cause) { super(message, cause); }
}
