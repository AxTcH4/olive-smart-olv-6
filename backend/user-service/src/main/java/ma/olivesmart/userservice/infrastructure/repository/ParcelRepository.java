package ma.olivesmart.userservice.infrastructure.repository;



import ma.olivesmart.userservice.domain.model.Parcel;
import org.springframework.data.jpa.repository.JpaRepository;

import java.util.List;

public interface ParcelRepository extends JpaRepository<Parcel, Long> {

    List<Parcel> findByOwnerIdOrderByCreatedAtDesc(Long ownerId);

    java.util.Optional<Parcel> findByPublicId(java.util.UUID publicId);

    List<Parcel> findByPublicIdIsNull();
}