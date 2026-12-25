package ma.olivesmart.analysisservice.entities;

import jakarta.persistence.*;
import lombok.Getter;
import lombok.NoArgsConstructor;
import lombok.Setter;

import java.util.UUID;

/**
 * Référence d'une acquisition utilisée par une analyse. Les métadonnées de l'acquisition
 * restent chez tree-tracking-service : on ne garde que l'identifiant.
 */
@Entity
@Table(name = "analysis_acquisitions",
        uniqueConstraints = @UniqueConstraint(name = "uk_job_acquisition", columnNames = {"jobId", "acquisitionId"}))
@Getter
@Setter
@NoArgsConstructor
public class AnalysisAcquisitionReference {

    @Id
    @GeneratedValue(strategy = GenerationType.UUID)
    private UUID id;

    @Column(nullable = false)
    private UUID jobId;

    @Column(nullable = false)
    private UUID acquisitionId;

    public AnalysisAcquisitionReference(UUID jobId, UUID acquisitionId) {
        this.jobId = jobId;
        this.acquisitionId = acquisitionId;
    }
}
