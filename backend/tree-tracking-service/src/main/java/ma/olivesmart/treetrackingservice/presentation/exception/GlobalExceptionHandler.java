package ma.olivesmart.treetrackingservice.presentation.exception;

import ma.olivesmart.contract.ApiResponse;
import ma.olivesmart.treetrackingservice.domain.exception.*;
import org.springframework.http.HttpStatus;
import org.springframework.http.ResponseEntity;
import org.springframework.http.converter.HttpMessageNotReadableException;
import org.springframework.web.bind.MethodArgumentNotValidException;
import org.springframework.web.bind.annotation.ExceptionHandler;
import org.springframework.web.bind.annotation.RestControllerAdvice;

@RestControllerAdvice
public class GlobalExceptionHandler {

    @ExceptionHandler(InvalidObservationException.class)
    public ResponseEntity<ApiResponse<Void>> invalid(InvalidObservationException ex) {
        return build(HttpStatus.BAD_REQUEST, ex.getMessage(), "INVALID_OBSERVATION");
    }

    @ExceptionHandler(AcquisitionConflictException.class)
    public ResponseEntity<ApiResponse<Void>> conflict(AcquisitionConflictException ex) {
        return build(HttpStatus.CONFLICT, ex.getMessage(), "ACQUISITION_CONFLICT");
    }

    @ExceptionHandler(TreeNotFoundException.class)
    public ResponseEntity<ApiResponse<Void>> notFound(TreeNotFoundException ex) {
        return build(HttpStatus.NOT_FOUND, ex.getMessage(), "TREE_NOT_FOUND");
    }

    @ExceptionHandler(AcquisitionNotFoundException.class)
    public ResponseEntity<ApiResponse<Void>> acquisitionNotFound(AcquisitionNotFoundException ex) {
        return build(HttpStatus.NOT_FOUND, ex.getMessage(), "ACQUISITION_NOT_FOUND");
    }

    @ExceptionHandler(InvalidParcelReferenceException.class)
    public ResponseEntity<ApiResponse<Void>> invalidParcel(InvalidParcelReferenceException ex) {
        return build(HttpStatus.BAD_REQUEST, ex.getMessage(), "VALIDATION_ERROR");
    }

    @ExceptionHandler(ParcelNotFoundException.class)
    public ResponseEntity<ApiResponse<Void>> parcelNotFound(ParcelNotFoundException ex) {
        return build(HttpStatus.NOT_FOUND, ex.getMessage(), "PARCEL_NOT_FOUND");
    }

    @ExceptionHandler(org.springframework.web.method.annotation.MethodArgumentTypeMismatchException.class)
    public ResponseEntity<ApiResponse<Void>> badPathValue(Exception ex) {
        return build(HttpStatus.BAD_REQUEST, "Invalid path parameter", "VALIDATION_ERROR");
    }

    @ExceptionHandler({MethodArgumentNotValidException.class, HttpMessageNotReadableException.class})
    public ResponseEntity<ApiResponse<Void>> badRequest(Exception ex) {
        return build(HttpStatus.BAD_REQUEST, "Invalid request body", "VALIDATION_ERROR");
    }

    private ResponseEntity<ApiResponse<Void>> build(HttpStatus status, String message, String code) {
        return ResponseEntity.status(status).body(ApiResponse.failure(message, code));
    }
}