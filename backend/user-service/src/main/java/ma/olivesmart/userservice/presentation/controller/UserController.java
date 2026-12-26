package ma.olivesmart.userservice.presentation.controller;

import lombok.RequiredArgsConstructor;
import ma.olivesmart.contract.ApiResponse;
import ma.olivesmart.userservice.application.service.UserService;
import ma.olivesmart.userservice.presentation.dto.UserResponse;
import org.springframework.http.ResponseEntity;
import org.springframework.security.core.annotation.AuthenticationPrincipal;
import org.springframework.security.oauth2.jwt.Jwt;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;

@RestController
@RequestMapping("/api/users")
@RequiredArgsConstructor
public class UserController {

    private final UserService userService;

    @GetMapping("/me")
    public ResponseEntity<ApiResponse<UserResponse>> me(@AuthenticationPrincipal Jwt jwt) {
        var user = userService.getById(((Number) jwt.getClaim("uid")).longValue());
        return ResponseEntity.ok(ApiResponse.success("User retrieved successfully", UserResponse.from(user)));
    }
}