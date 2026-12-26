package ma.olivesmart.userservice.domain.model;

import jakarta.persistence.*;
import lombok.Getter;
import lombok.NoArgsConstructor;
import lombok.Setter;

import java.time.Instant;

@Entity
@Table(name = "parcels")
@Getter
@Setter
@NoArgsConstructor
public class Parcel {

    @Id
    @GeneratedValue(strategy = GenerationType.IDENTITY)
    private Long id;

    /** Public identifier (UUID) used in the API and by the other services; the numeric id stays internal. */
    @org.hibernate.annotations.JdbcTypeCode(org.hibernate.type.SqlTypes.CHAR)
    @Column(length = 36, unique = true, columnDefinition = "CHAR(36)")
    private java.util.UUID publicId = java.util.UUID.randomUUID();

    /** UUID of the owner (the JWT subject), as ParcelDTO.userId expects it. */
    @org.hibernate.annotations.JdbcTypeCode(org.hibernate.type.SqlTypes.CHAR)
    @Column(length = 36, columnDefinition = "CHAR(36)")
    private java.util.UUID ownerPublicId;

    @Column(nullable = false)
    private Long ownerId;

    @Column(nullable = false)
    private String name;

    @Column(length = 1000)
    private String description;

    @Column(nullable = false, columnDefinition = "TEXT")
    private String geometryWkt;

    @Column(nullable = false)
    private Double areaHectares;

    @Column(nullable = false)
    private Double centroidLongitude;

    @Column(nullable = false)
    private Double centroidLatitude;

    @Column(nullable = false, updatable = false)
    private Instant createdAt = Instant.now();

    @Column(nullable = false)
    private Instant updatedAt = Instant.now();
}