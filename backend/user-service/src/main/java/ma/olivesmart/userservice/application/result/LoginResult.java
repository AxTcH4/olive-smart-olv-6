package ma.olivesmart.userservice.application.result;

import ma.olivesmart.userservice.domain.model.User;

public record LoginResult(User user, String token, long expiresInSeconds) {
}