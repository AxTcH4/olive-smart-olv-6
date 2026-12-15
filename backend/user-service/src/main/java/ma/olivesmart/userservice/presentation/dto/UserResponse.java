package ma.olivesmart.userservice.presentation.dto;

import ma.olivesmart.userservice.domain.Role;
import ma.olivesmart.userservice.domain.User;

public record UserResponse(Long id, String email, String fullName, Role role) {

    public static UserResponse from(User user) {
        return new UserResponse(user.getId(), user.getEmail(), user.getFullName(), user.getRole());
    }
}