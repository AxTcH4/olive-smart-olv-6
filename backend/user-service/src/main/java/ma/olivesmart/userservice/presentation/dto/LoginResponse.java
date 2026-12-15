package ma.olivesmart.userservice.presentation.dto;

public record LoginResponse(String accessToken, String tokenType, long expiresIn, UserResponse user) {
}