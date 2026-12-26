package ma.olivesmart.analysisservice.exceptions;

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

/** Convertit les exceptions en réponse ApiResponse : le statut HTTP est choisi ici, pas dans le métier. */
@RestControllerAdvice
public class GlobalExceptionHandler {

    private static final Logger log = LoggerFactory.getLogger(GlobalExceptionHandler.class);

    @ExceptionHandler({AnalysisJobNotFoundException.class, ParcelNotFoundException.class})
    public ResponseEntity<ApiResponse<Void>> notFound(AnalysisException e) {
        return error(HttpStatus.NOT_FOUND, e);
    }

    @ExceptionHandler({InvalidAnalysisPeriodException.class, InvalidFinalStatusException.class, InvalidParcelException.class})
    public ResponseEntity<ApiResponse<Void>> badRequest(AnalysisException e) {
        return error(HttpStatus.BAD_REQUEST, e);
    }

    @ExceptionHandler({AnalysisJobAlreadyRunningException.class, AnalysisJobNotCompletedException.class,
            AnalysisJobAlreadyFinishedException.class})
    public ResponseEntity<ApiResponse<Void>> conflict(AnalysisException e) {
        return error(HttpStatus.CONFLICT, e);
    }

    @ExceptionHandler({UserServiceUnavailableException.class, MessageBrokerUnavailableException.class})
    public ResponseEntity<ApiResponse<Void>> unavailable(AnalysisException e) {
        return error(HttpStatus.SERVICE_UNAVAILABLE, e);
    }

    @ExceptionHandler(MethodArgumentNotValidException.class)
    public ResponseEntity<ApiResponse<Void>> invalid(MethodArgumentNotValidException e) {
        String fields = String.join(", ", e.getBindingResult().getFieldErrors().stream()
                .map(f -> f.getField() + " " + f.getDefaultMessage()).toList());
        return error(HttpStatus.BAD_REQUEST, "Requête invalide : " + fields, "VALIDATION_ERROR");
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

    private ResponseEntity<ApiResponse<Void>> error(HttpStatus status, AnalysisException e) {
        return error(status, e.getMessage(), e.getCode());
    }

    private ResponseEntity<ApiResponse<Void>> error(HttpStatus status, String message, String code) {
        return ResponseEntity.status(status).body(ApiResponse.failure(message, code));
    }
}
