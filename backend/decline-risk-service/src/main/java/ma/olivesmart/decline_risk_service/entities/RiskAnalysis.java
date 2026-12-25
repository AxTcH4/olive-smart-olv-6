package ma.olivesmart.decline_risk_service.entities;

import ma.olivesmart.decline_risk_service.domains.RiskStatus;
import jakarta.persistence.*;
import lombok.Getter;
import lombok.NoArgsConstructor;
import lombok.Setter;

import java.time.Instant;
import java.util.ArrayList;
import java.util.List;
import java.util.UUID;

/**
 * État de risque courant d'un arbre suivi. Chaque nouvelle évaluation met à jour cet état
 * et ajoute une entrée à la chronologie, qui n'est jamais modifiée.
 * treeId, parcelId et analysisJobId sont des références vers d'autres services (pas de clé étrangère).
 */
@Entity
@Table(name = "risk_analyses", indexes = {
        @Index(name = "idx_risk_tree", columnList = "treeId", unique = true),
        @Index(name = "idx_risk_parcel", columnList = "parcelId"),
        @Index(name = "idx_risk_status", columnList = "status"),
        @Index(name = "idx_risk_evaluated_at", columnList = "evaluatedAt")
})
@Getter
@Setter
@NoArgsConstructor
public class RiskAnalysis {

    @Id
    @GeneratedValue(strategy = GenerationType.UUID)
    private UUID id;

    @Column(nullable = false)
    private UUID treeId;

    @Column(nullable = false)
    private UUID analysisJobId;

    private UUID parcelId;

    private Double representativeLatitude;

    private Double representativeLongitude;

    @Column(nullable = false)
    private Double declineScore;

    @Enumerated(EnumType.STRING)
    @Column(nullable = false, length = 32)
    private RiskStatus status;

    @Column(nullable = false)
    private Instant evaluatedAt;

    @OneToMany(mappedBy = "riskAnalysis", cascade = CascadeType.ALL, orphanRemoval = true)
    @OrderBy("analysisDate ASC, recordedAt ASC")
    private List<RiskChronologyEntry> chronology = new ArrayList<>();

    public void addChronologyEntry(RiskChronologyEntry entry) {
        entry.setRiskAnalysis(this);
        chronology.add(entry);
    }
}
