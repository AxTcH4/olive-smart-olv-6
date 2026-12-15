package ma.olivesmart.userservice.domain;

public class InvalidRoleException extends RuntimeException {
    public InvalidRoleException() {
        super("This role cannot be chosen at registration");
    }
}