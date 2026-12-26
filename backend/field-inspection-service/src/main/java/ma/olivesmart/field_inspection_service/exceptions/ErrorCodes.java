package ma.olivesmart.field_inspection_service.exceptions;

/** ASSUMPTION: the PDF defines no error code strings. */
public final class ErrorCodes {
    public static final String NOT_FOUND = "NOT_FOUND";
    public static final String CONFLICT = "CONFLICT";
    public static final String UPSTREAM_UNAVAILABLE = "UPSTREAM_UNAVAILABLE";
    public static final String VALIDATION_ERROR = "VALIDATION_ERROR";
    public static final String MALFORMED_REQUEST = "MALFORMED_REQUEST";
    public static final String UNSUPPORTED_MEDIA_TYPE = "UNSUPPORTED_MEDIA_TYPE";
    public static final String UNAUTHENTICATED = "UNAUTHENTICATED";
    public static final String INVALID_IDENTITY = "INVALID_IDENTITY";

    private ErrorCodes() {}
}
