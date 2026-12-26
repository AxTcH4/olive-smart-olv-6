package ma.olivesmart.userservice.infrastructure;

import lombok.RequiredArgsConstructor;
import ma.olivesmart.userservice.infrastructure.repository.ParcelRepository;
import ma.olivesmart.userservice.infrastructure.repository.UserRepository;
import org.springframework.boot.ApplicationArguments;
import org.springframework.boot.ApplicationRunner;
import org.springframework.stereotype.Component;
import org.springframework.transaction.annotation.Transactional;

import java.util.UUID;

/** Gives a UUID to parcels and owners created before public ids existed (Hibernate update leaves the new columns null). */
@Component
@RequiredArgsConstructor
public class ParcelPublicIdBackfill implements ApplicationRunner {

    private final ParcelRepository parcels;
    private final UserRepository users;

    @Override
    @Transactional
    public void run(ApplicationArguments args) {
        users.findAll().stream().filter(u -> u.getPublicId() == null).forEach(u -> {
            u.setPublicId(UUID.randomUUID());
            users.save(u);
        });
        parcels.findAll().stream().filter(p -> p.getPublicId() == null || p.getOwnerPublicId() == null).forEach(p -> {
            if (p.getPublicId() == null) p.setPublicId(UUID.randomUUID());
            if (p.getOwnerPublicId() == null) users.findById(p.getOwnerId()).ifPresent(u -> p.setOwnerPublicId(u.getPublicId()));
            parcels.save(p);
        });
    }
}
