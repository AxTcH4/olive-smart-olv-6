package ma.olivesmart.field_inspection_service.entities;

import ma.olivesmart.field_inspection_service.domains.MissionStatus;
import jakarta.persistence.*;
import org.hibernate.annotations.JdbcTypeCode;
import org.hibernate.type.SqlTypes;
import java.time.Instant;
import java.util.UUID;

@Entity
@Table(name = "inspection_missions")
public class InspectionMission {

    @Id
    @GeneratedValue(strategy = GenerationType.UUID)
    @Column(updatable = false, nullable = false, length = 36)
    @JdbcTypeCode(SqlTypes.CHAR)
    private UUID id;

    @Column(nullable = false)
    private String title;

    @Enumerated(EnumType.STRING)
    @Column(nullable = false, length = 20)
    private MissionStatus status;

    @Column(name = "planned_at")
    private Instant plannedAt;

    /** Plain reference to the user (no cross-service FK). Set from the JWT subject (UUID); null only when security is off. */
    @Column(name = "created_by", length = 36)
    @JdbcTypeCode(SqlTypes.CHAR)
    private UUID createdBy;

    protected InspectionMission() {}

    public static InspectionMission create(String title, Instant plannedAt, MissionStatus status, UUID createdBy) {
        InspectionMission m = new InspectionMission();
        m.title = title;
        m.plannedAt = plannedAt;
        m.status = status;
        m.createdBy = createdBy;
        return m;
    }

    public UUID getId() { return id; }
    public String getTitle() { return title; }
    public MissionStatus getStatus() { return status; }
    public Instant getPlannedAt() { return plannedAt; }
    public UUID getCreatedBy() { return createdBy; }
}
