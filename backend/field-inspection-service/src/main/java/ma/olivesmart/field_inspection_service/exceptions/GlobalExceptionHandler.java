package ma.olivesmart.field_inspection_service.exceptions;

import ma.olivesmart.contract.ApiResponse;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.http.HttpStatus;
import org.springframework.http.ResponseEntity;
import org.springframework.http.converter.HttpMessageNotReadableException;
import org.springframework.web.HttpMediaTypeNotSupportedException;
import org.springframework.web.bind.MethodArgumentNotValidException;
import org.springframework.web.bind.MissingServletRequestParameterException;
import org.springframework.web.bind.annotation.ExceptionHandler;
import org.springframework.web.bind.annotation.RestControllerAdvice;
import org.springframework.web.method.annotation.MethodArgumentTypeMismatchException;

@RestControllerAdvice
public class GlobalExceptionHandler {

    private static final Logger log = LoggerFactory.getLogger(GlobalExceptionHandler.class);

    @ExceptionHandler(ResourceNotFoundException.class)
    ResponseEntity<ApiResponse<Void>> notFound(ResourceNotFoundException e) {
        return body(HttpStatus.NOT_FOUND, e.getMessage(), ErrorCodes.NOT_FOUND);
    }

    @ExceptionHandler(InvalidIdentityException.class)
    ResponseEntity<ApiResponse<Void>> invalidIdentity(InvalidIdentityException e) {
        return body(HttpStatus.UNAUTHORIZED, e.getMessage(), ErrorCodes.INVALID_IDENTITY);
    }

    @ExceptionHandler(ConflictException.class)
    ResponseEntity<ApiResponse<Void>> conflict(ConflictException e) {
        return body(HttpStatus.CONFLICT, e.getMessage(), ErrorCodes.CONFLICT);
    }

    @ExceptionHandler(UpstreamUnavailableException.class)
    ResponseEntity<ApiResponse<Void>> upstream(UpstreamUnavailableException e) {
        log.warn("Upstream failure: {}", e.getMessage(), e);
        return body(HttpStatus.SERVICE_UNAVAILABLE, "A dependent service is unavailable", ErrorCodes.UPSTREAM_UNAVAILABLE);
    }

    @ExceptionHandler(MethodArgumentNotValidException.class)
    ResponseEntity<ApiResponse<Void>> invalid(MethodArgumentNotValidException e) {
        String msg = e.getBindingResult().getFieldErrors().stream()
                .map(f -> f.getField() + " " + f.getDefaultMessage()).sorted().reduce((a, b) -> a + "; " + b)
                .orElse("Validation failed");
        return body(HttpStatus.BAD_REQUEST, msg, ErrorCodes.VALIDATION_ERROR);
    }

    @ExceptionHandler({HttpMessageNotReadableException.class, MethodArgumentTypeMismatchException.class,
            MissingServletRequestParameterException.class})
    ResponseEntity<ApiResponse<Void>> malformed(Exception e) {
        return body(HttpStatus.BAD_REQUEST, "Malformed or invalid request", ErrorCodes.MALFORMED_REQUEST);
    }

    @ExceptionHandler(HttpMediaTypeNotSupportedException.class)
    ResponseEntity<ApiResponse<Void>> mediaType(HttpMediaTypeNotSupportedException e) {
        return body(HttpStatus.UNSUPPORTED_MEDIA_TYPE, "Unsupported media type", ErrorCodes.UNSUPPORTED_MEDIA_TYPE);
    }

    private static ResponseEntity<ApiResponse<Void>> body(HttpStatus status, String message, String code) {
        return ResponseEntity.status(status).body(ApiResponse.failure(message, code));
    }
}
