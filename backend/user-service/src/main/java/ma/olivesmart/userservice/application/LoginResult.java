package ma.olivesmart.userservice.application;

import ma.olivesmart.userservice.domain.User;

public record LoginResult(User user, String token, long expiresInSeconds) {
}