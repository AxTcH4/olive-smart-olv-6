package ma.olivesmart.userservice.domain.exception;

public class ParcelNotFoundException extends RuntimeException {
    public ParcelNotFoundException() {
        super("Parcel not found");
    }
}