package ma.olivesmart.analysisservice.entities;

import jakarta.persistence.*;
import lombok.Getter;
import lombok.NoArgsConstructor;
import lombok.Setter;

import java.time.Instant;
import java.time.LocalDate;
import java.util.UUID;

/**
 * Image fournie par l'utilisateur (orthophoto ou photo drone georeferencee). Elle sert d'acquisition a toute parcelle
 * qui recouvre son emprise, dans la meme logique que l'archive locale.
 */
@Entity
@Table(name = "uploaded_images")
@Getter
@Setter
@NoArgsConstructor
public class UploadedImage {
    @Id
    @GeneratedValue(strategy = GenerationType.UUID)
    private UUID id;
    @Column(nullable = false)
    private LocalDate acquisitionDate;
    @Column(nullable = false, length = 1000)
    private String imageReference;
    @Column(nullable = false)
    private String sourceReference;
    @Column(nullable = false, columnDefinition = "TEXT")
    private String footprintJson;
    @Column(nullable = false)
    private double minLon;
    @Column(nullable = false)
    private double minLat;
    @Column(nullable = false)
    private double maxLon;
    @Column(nullable = false)
    private double maxLat;
    private Double gsdM;
    private String georeferencing;
    @Column(nullable = false, updatable = false)
    private Instant createdAt = Instant.now();
}
