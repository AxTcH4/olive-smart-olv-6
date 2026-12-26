package ma.olivesmart.userservice.application.service;

import lombok.RequiredArgsConstructor;
import ma.olivesmart.userservice.domain.model.User;
import ma.olivesmart.userservice.domain.exception.UserNotFoundException;
import ma.olivesmart.userservice.infrastructure.repository.UserRepository;
import org.springframework.stereotype.Service;

@Service
@RequiredArgsConstructor
public class UserService {

    private final UserRepository userRepository;

    public User getById(Long id) {
        return userRepository.findById(id).orElseThrow(UserNotFoundException::new);
    }
}