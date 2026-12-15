package ma.olivesmart.userservice.application;

import lombok.RequiredArgsConstructor;
import ma.olivesmart.userservice.domain.User;
import ma.olivesmart.userservice.domain.UserNotFoundException;
import ma.olivesmart.userservice.infrastructure.UserRepository;
import org.springframework.stereotype.Service;

@Service
@RequiredArgsConstructor
public class UserService {

    private final UserRepository userRepository;

    public User getById(Long id) {
        return userRepository.findById(id).orElseThrow(UserNotFoundException::new);
    }
}