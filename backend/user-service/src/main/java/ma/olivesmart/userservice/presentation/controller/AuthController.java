package ma.olivesmart.userservice.presentation.controller;

import jakarta.validation.Valid;
import lombok.RequiredArgsConstructor;
import ma.olivesmart.contract.ApiResponse;
import ma.olivesmart.userservice.application.service.AuthService;
import ma.olivesmart.userservice.application.result.LoginResult;
import ma.olivesmart.userservice.domain.model.User;
import ma.olivesmart.userservice.presentation.dto.*;
import org.springframework.http.HttpStatus;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.*;

@RestController
@RequestMapping("/api/auth")
@RequiredArgsConstructor
public class AuthController {

    private final AuthService authService;

    @PostMapping("/register")
    public ResponseEntity<ApiResponse<UserResponse>> register(@Valid @RequestBody RegisterRequest request) {
        User user = authService.register(request.email(), request.password(), request.fullName(), request.role());
        return ResponseEntity.status(HttpStatus.CREATED)
                .body(ApiResponse.success("User registered successfully", UserResponse.from(user)));
    }

    @PostMapping("/login")
    public ResponseEntity<ApiResponse<LoginResponse>> login(@Valid @RequestBody LoginRequest request) {
        LoginResult result = authService.login(request.email(), request.password());
        LoginResponse body = new LoginResponse(
                result.token(), "Bearer", result.expiresInSeconds(), UserResponse.from(result.user()));
        return ResponseEntity.ok(ApiResponse.success("Login successful", body));
    }
}