package ma.olivesmart.field_inspection_service.entities;

import ma.olivesmart.field_inspection_service.domains.TreeCondition;
import jakarta.persistence.*;
import org.hibernate.annotations.JdbcTypeCode;
import org.hibernate.type.SqlTypes;
import java.time.Instant;
import java.util.ArrayList;
import java.util.Collections;
import java.util.List;
import java.util.UUID;

/** Append-only: no setters, no update/delete methods are exposed anywhere. */
@Entity
@Table(name = "tree_inspections", indexes = {
        @Index(name = "idx_ti_tree_inspected", columnList = "tree_id, inspected_at"),
        @Index(name = "idx_ti_condition_inspected", columnList = "confirmed_condition, inspected_at")
})
public class TreeInspection {

    @Id
    @GeneratedValue(strategy = GenerationType.UUID)
    @Column(updatable = false, nullable = false, length = 36)
    @JdbcTypeCode(SqlTypes.CHAR)
    private UUID id;

    /** U3 (approved): optional. */
    @ManyToOne(fetch = FetchType.LAZY, optional = true)
    @JoinColumn(name = "mission_id")
    private InspectionMission mission;

    /** Plain reference to Tree Tracking; no FK. */
    @Column(name = "tree_id", nullable = false, updatable = false, length = 36)
    @JdbcTypeCode(SqlTypes.CHAR)
    private UUID treeId;

    /** U3 (approved): optional. Plain reference to Decline Risk; no FK. */
    @Column(name = "risk_analysis_id", updatable = false, length = 36)
    @JdbcTypeCode(SqlTypes.CHAR)
    private UUID riskAnalysisId;

    @Column(name = "inspector_id", updatable = false, length = 36)
    @JdbcTypeCode(SqlTypes.CHAR)
    private UUID inspectorId;

    @Enumerated(EnumType.STRING)
    @Column(name = "confirmed_condition", nullable = false, length = 20, updatable = false)
    private TreeCondition confirmedCondition;

    @Column(length = 2000, updatable = false)
    private String notes;

    @Column(name = "inspected_at", nullable = false, updatable = false)
    private Instant inspectedAt;

    @OneToMany(mappedBy = "inspection", cascade = CascadeType.ALL, orphanRemoval = true)
    private List<InspectionPhoto> photos = new ArrayList<>();

    protected TreeInspection() {}

    public static TreeInspection create(InspectionMission mission, UUID treeId, UUID riskAnalysisId, UUID inspectorId,
                                        TreeCondition confirmedCondition, String notes, Instant inspectedAt) {
        TreeInspection i = new TreeInspection();
        i.mission = mission;
        i.treeId = treeId;
        i.riskAnalysisId = riskAnalysisId;
        i.inspectorId = inspectorId;
        i.confirmedCondition = confirmedCondition;
        i.notes = notes;
        i.inspectedAt = inspectedAt;
        return i;
    }

    public InspectionPhoto addPhoto(String storageReference, Instant capturedAt) {
        InspectionPhoto p = InspectionPhoto.create(this, storageReference, capturedAt);
        photos.add(p);
        return p;
    }

    public UUID getId() { return id; }
    public InspectionMission getMission() { return mission; }
    public UUID getTreeId() { return treeId; }
    public UUID getRiskAnalysisId() { return riskAnalysisId; }
    public UUID getInspectorId() { return inspectorId; }
    public TreeCondition getConfirmedCondition() { return confirmedCondition; }
    public String getNotes() { return notes; }
    public Instant getInspectedAt() { return inspectedAt; }
    public List<InspectionPhoto> getPhotos() { return Collections.unmodifiableList(photos); }
}
