package ma.olivesmart.userservice.application.service;



import lombok.RequiredArgsConstructor;
import ma.olivesmart.userservice.domain.model.Parcel;
import ma.olivesmart.userservice.domain.model.ParcelGeometry;
import ma.olivesmart.userservice.domain.exception.ParcelNotFoundException;
import ma.olivesmart.userservice.infrastructure.repository.ParcelRepository;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

import java.time.Instant;
import java.util.List;

@Service
@RequiredArgsConstructor
public class ParcelService {

    private final ParcelRepository parcelRepository;

    @Transactional
    public Parcel create(Long ownerId, java.util.UUID ownerPublicId, String name, String description,
                         List<List<List<Double>>> coordinates) {
        ParcelGeometry geometry = ParcelGeometry.fromGeoJsonCoordinates(coordinates);
        Parcel parcel = new Parcel();
        parcel.setOwnerId(ownerId);
        parcel.setOwnerPublicId(ownerPublicId);
        apply(parcel, name, description, geometry);
        return parcelRepository.save(parcel);
    }

    @Transactional(readOnly = true)
    public List<Parcel> list(Long userId, boolean admin) {
        return admin ? parcelRepository.findAll()
                : parcelRepository.findByOwnerIdOrderByCreatedAtDesc(userId);
    }

    @Transactional(readOnly = true)
    public Parcel get(java.util.UUID id, Long userId, boolean admin) {
        return accessible(id, userId, admin);
    }

    @Transactional
    public Parcel update(java.util.UUID id, Long userId, boolean admin, String name, String description,
                         List<List<List<Double>>> coordinates) {
        Parcel parcel = accessible(id, userId, admin);
        apply(parcel, name, description, ParcelGeometry.fromGeoJsonCoordinates(coordinates));
        return parcelRepository.save(parcel);
    }

    @Transactional
    public void delete(java.util.UUID id, Long userId, boolean admin) {
        parcelRepository.delete(accessible(id, userId, admin));
    }

    private Parcel accessible(java.util.UUID id, Long userId, boolean admin) {
        Parcel parcel = parcelRepository.findByPublicId(id).orElseThrow(ParcelNotFoundException::new);
        if (!admin && !parcel.getOwnerId().equals(userId)) {
            throw new ParcelNotFoundException(); // on ne révèle pas l'existence de la parcelle d'un autre
        }
        return parcel;
    }

    private void apply(Parcel parcel, String name, String description, ParcelGeometry geometry) {
        parcel.setName(name.trim());
        parcel.setDescription(description);
        parcel.setGeometryWkt(geometry.wkt());
        parcel.setAreaHectares(Math.round(geometry.areaHectares() * 10_000.0) / 10_000.0);
        parcel.setCentroidLongitude(geometry.centroidLongitude());
        parcel.setCentroidLatitude(geometry.centroidLatitude());
        parcel.setUpdatedAt(Instant.now());
    }
}