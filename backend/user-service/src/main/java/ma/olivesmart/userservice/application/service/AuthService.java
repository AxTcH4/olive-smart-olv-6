package ma.olivesmart.userservice.application.service;

import lombok.RequiredArgsConstructor;
import ma.olivesmart.userservice.application.result.LoginResult;
import ma.olivesmart.userservice.domain.exception.EmailAlreadyUsedException;
import ma.olivesmart.userservice.domain.exception.InvalidCredentialsException;
import ma.olivesmart.userservice.domain.exception.InvalidRoleException;
import ma.olivesmart.userservice.domain.model.Role;
import ma.olivesmart.userservice.domain.model.User;
import ma.olivesmart.userservice.infrastructure.security.JwtService;
import ma.olivesmart.userservice.infrastructure.repository.UserRepository;
import org.springframework.security.crypto.password.PasswordEncoder;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

@Service
@RequiredArgsConstructor
public class AuthService {

    private final UserRepository userRepository;
    private final PasswordEncoder passwordEncoder;
    private final JwtService jwtService;

    @Transactional
    public User register(String email, String rawPassword, String fullName, Role role) {
        Role effectiveRole = (role == null) ? Role.FARMER : role;
        if (effectiveRole == Role.ADMIN) {
            throw new InvalidRoleException();
        }
        String normalizedEmail = email.trim().toLowerCase();
        if (userRepository.existsByEmail(normalizedEmail)) {
            throw new EmailAlreadyUsedException();
        }
        User user = new User();
        user.setEmail(normalizedEmail);
        user.setPasswordHash(passwordEncoder.encode(rawPassword));
        user.setFullName(fullName.trim());
        user.setRole(effectiveRole);
        return userRepository.save(user);
    }

    @Transactional
    public LoginResult login(String email, String rawPassword) {
        User user = userRepository.findByEmail(email.trim().toLowerCase())
                .orElseThrow(InvalidCredentialsException::new);
        if (!passwordEncoder.matches(rawPassword, user.getPasswordHash())) {
            throw new InvalidCredentialsException();
        }
        if (user.getPublicId() == null) { user.setPublicId(java.util.UUID.randomUUID()); userRepository.save(user); }
        return new LoginResult(user, jwtService.generateToken(user), jwtService.getExpirationSeconds());
    }
}