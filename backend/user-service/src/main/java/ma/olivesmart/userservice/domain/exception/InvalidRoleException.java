package ma.olivesmart.userservice.domain.exception;

public class InvalidRoleException extends RuntimeException {
    public InvalidRoleException() {
        super("This role cannot be chosen at registration");
    }
}