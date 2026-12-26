package ma.olivesmart.decline_risk_service.entities;

import ma.olivesmart.decline_risk_service.domains.RiskStatus;
import jakarta.persistence.*;
import lombok.Getter;
import lombok.NoArgsConstructor;
import lombok.Setter;

import java.time.Instant;
import java.time.LocalDate;
import java.util.UUID;

/**
 * Une évaluation passée d'un arbre. Une entrée par analyse : analysisJobId permet de refuser
 * qu'un même job soit compté deux fois (règle de persistance).
 */
@Entity
@Table(name = "risk_chronology_entries",
        uniqueConstraints = @UniqueConstraint(name = "uk_chronology_job", columnNames = {"risk_analysis_id", "analysisJobId"}))
@Getter
@Setter
@NoArgsConstructor
public class RiskChronologyEntry {

    @Id
    @GeneratedValue(strategy = GenerationType.UUID)
    private UUID id;

    @ManyToOne(fetch = FetchType.LAZY, optional = false)
    @JoinColumn(name = "risk_analysis_id", nullable = false, updatable = false)
    private RiskAnalysis riskAnalysis;

    @Column(nullable = false, updatable = false)
    private UUID analysisJobId;

    @Column(nullable = false, updatable = false)
    private LocalDate analysisDate;

    @Column(nullable = false, updatable = false)
    private Double declineScore;

    @Enumerated(EnumType.STRING)
    @Column(nullable = false, updatable = false, length = 32)
    private RiskStatus status;

    @Column(nullable = false, updatable = false)
    private Instant recordedAt;
}
