package ma.olivesmart.analysisservice.entities;

import jakarta.persistence.*;
import lombok.Getter;
import lombok.NoArgsConstructor;
import lombok.Setter;

import java.time.Instant;
import java.util.UUID;

/**
 * Indicateurs de changement d'un arbre suivi pour une analyse (sortie du Change Detection Worker).
 * treeId est l'identifiant stable attribué par tree-tracking-service.
 */
@Entity
@Table(name = "change_indicators",
        uniqueConstraints = @UniqueConstraint(name = "uk_job_tree", columnNames = {"jobId", "treeId"}),
        indexes = @Index(name = "idx_indicators_tree", columnList = "treeId"))
@Getter
@Setter
@NoArgsConstructor
public class ChangeIndicators {

    @Id
    @GeneratedValue(strategy = GenerationType.UUID)
    private UUID id;

    @Column(nullable = false)
    private UUID jobId;

    @Column(nullable = false)
    private UUID treeId;

    @Column(nullable = false)
    private Double crownAreaVariation;

    @Column(nullable = false)
    private Double vegetationVariation;

    @Column(nullable = false)
    private Double changeScore;

    /** Décision des garde-fous du modèle (NO_ALERT, BATCH_SUSPENDED...). */
    @Column(length = 32)
    private String qualityStatus;

    @Column(nullable = false)
    private Boolean reliable;

    @Column(nullable = false)
    private Instant computedAt;
}
