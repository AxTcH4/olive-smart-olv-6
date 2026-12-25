package ma.olivesmart.analysisservice.entities;

import ma.olivesmart.analysisservice.domains.AnalysisStatus;
import jakarta.persistence.*;
import lombok.Getter;
import lombok.NoArgsConstructor;
import lombok.Setter;

import java.time.Instant;
import java.time.LocalDate;
import java.util.UUID;

/**
 * Une analyse temporelle demandée pour une parcelle et une période.
 * parcelId et createdBy sont des références vers user-service (pas de clé étrangère).
 */
@Entity
@Table(name = "analysis_jobs", indexes = {
        @Index(name = "idx_job_parcel", columnList = "parcelId"),
        @Index(name = "idx_job_status", columnList = "status")
})
@Getter
@Setter
@NoArgsConstructor
public class AnalysisJob {

    @Id
    @GeneratedValue(strategy = GenerationType.UUID)
    private UUID id;

    @Column(nullable = false)
    private UUID parcelId;

    @Column(nullable = false)
    private LocalDate dateFrom;

    @Column(nullable = false)
    private LocalDate dateTo;

    @Enumerated(EnumType.STRING)
    @Column(nullable = false, length = 16)
    private AnalysisStatus status;

    private UUID createdBy;

    @Column(nullable = false)
    private Instant createdAt;

    private Instant startedAt;

    private Instant completedAt;

    @Column(length = 64)
    private String failureCode;

    /** Explication lisible : cause d'un échec, ou analyse terminée sans résultat (aucune acquisition...). */
    @Column(length = 1000)
    private String statusMessage;

    /** Version du modèle de changement utilisé (reproductibilité, BNF12). */
    @Column(length = 64)
    private String modelVersion;
}
