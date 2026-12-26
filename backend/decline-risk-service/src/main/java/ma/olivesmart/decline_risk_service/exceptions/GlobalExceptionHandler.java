package ma.olivesmart.decline_risk_service.exceptions;

import ma.olivesmart.contract.ApiResponse;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.http.HttpStatus;
import org.springframework.web.HttpRequestMethodNotSupportedException;
import org.springframework.web.servlet.resource.NoResourceFoundException;
import org.springframework.http.ResponseEntity;
import org.springframework.http.converter.HttpMessageNotReadableException;
import org.springframework.web.bind.MethodArgumentNotValidException;
import org.springframework.web.bind.annotation.ExceptionHandler;
import org.springframework.web.bind.annotation.RestControllerAdvice;
import org.springframework.web.method.annotation.MethodArgumentTypeMismatchException;

/** Convertit les exceptions en réponse ApiResponse avec un code d'erreur stable. */
@RestControllerAdvice
public class GlobalExceptionHandler {

    private static final Logger log = LoggerFactory.getLogger(GlobalExceptionHandler.class);

    @ExceptionHandler(TreeNotFoundException.class)
    public ResponseEntity<ApiResponse<Void>> treeNotFound(TreeNotFoundException e) {
        return error(HttpStatus.NOT_FOUND, e.getMessage(), "TREE_NOT_FOUND");
    }

    @ExceptionHandler(TreeTrackingUnavailableException.class)
    public ResponseEntity<ApiResponse<Void>> dependency(TreeTrackingUnavailableException e) {
        return error(HttpStatus.SERVICE_UNAVAILABLE, e.getMessage(), "TREE_TRACKING_UNAVAILABLE");
    }

    @ExceptionHandler(InconsistentTreeReferenceException.class)
    public ResponseEntity<ApiResponse<Void>> inconsistent(InconsistentTreeReferenceException e) {
        return error(HttpStatus.CONFLICT, e.getMessage(), "INCONSISTENT_TREE_REFERENCE");
    }

    @ExceptionHandler(InvalidIndicatorsException.class)
    public ResponseEntity<ApiResponse<Void>> invalidIndicators(InvalidIndicatorsException e) {
        return error(HttpStatus.BAD_REQUEST, e.getMessage(), "INVALID_INDICATORS");
    }

    @ExceptionHandler(MethodArgumentNotValidException.class)
    public ResponseEntity<ApiResponse<Void>> invalid(MethodArgumentNotValidException e) {
        String fields = String.join(", ", e.getBindingResult().getFieldErrors().stream()
                .map(f -> f.getField() + " " + f.getDefaultMessage()).toList());
        return error(HttpStatus.BAD_REQUEST, "Indicateurs invalides : " + fields, "INVALID_INDICATORS");
    }

    @ExceptionHandler({HttpMessageNotReadableException.class, MethodArgumentTypeMismatchException.class})
    public ResponseEntity<ApiResponse<Void>> unreadable(Exception e) {
        return error(HttpStatus.BAD_REQUEST, "Requête illisible.", "INVALID_REQUEST");
    }

    @ExceptionHandler(NoResourceFoundException.class)
    public ResponseEntity<ApiResponse<Void>> notFound(NoResourceFoundException e) {
        return error(HttpStatus.NOT_FOUND, "Ressource introuvable.", "NOT_FOUND");
    }

    @ExceptionHandler(HttpRequestMethodNotSupportedException.class)
    public ResponseEntity<ApiResponse<Void>> methodNotAllowed(HttpRequestMethodNotSupportedException e) {
        return error(HttpStatus.METHOD_NOT_ALLOWED, "Méthode HTTP non supportée.", "METHOD_NOT_ALLOWED");
    }

    @ExceptionHandler(Exception.class)
    public ResponseEntity<ApiResponse<Void>> unexpected(Exception e) {
        log.error("Erreur inattendue", e);
        return error(HttpStatus.INTERNAL_SERVER_ERROR, "Erreur interne du service.", "INTERNAL_ERROR");
    }

    private ResponseEntity<ApiResponse<Void>> error(HttpStatus status, String message, String code) {
        return ResponseEntity.status(status).body(ApiResponse.failure(message, code));
    }
}
