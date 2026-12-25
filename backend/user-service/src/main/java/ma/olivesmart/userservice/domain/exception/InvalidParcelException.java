package ma.olivesmart.userservice.domain.exception;

public class InvalidParcelException extends RuntimeException {
    public InvalidParcelException(String message) {
        super(message);
    }
}