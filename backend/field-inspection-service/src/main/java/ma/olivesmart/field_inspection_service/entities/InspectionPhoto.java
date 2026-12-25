package ma.olivesmart.field_inspection_service.entities;

import jakarta.persistence.*;
import org.hibernate.annotations.JdbcTypeCode;
import org.hibernate.type.SqlTypes;
import java.time.Instant;
import java.util.UUID;

@Entity
@Table(name = "inspection_photos", indexes = @Index(name = "idx_ip_inspection", columnList = "inspection_id"))
public class InspectionPhoto {

    @Id
    @GeneratedValue(strategy = GenerationType.UUID)
    @Column(updatable = false, nullable = false, length = 36)
    @JdbcTypeCode(SqlTypes.CHAR)
    private UUID id;

    @ManyToOne(fetch = FetchType.LAZY, optional = false)
    @JoinColumn(name = "inspection_id", nullable = false)
    private TreeInspection inspection;

    @Column(name = "storage_reference", nullable = false, length = 1000)
    private String storageReference;

    /** ASSUMPTION: optional (the PDF does not say). */
    @Column(name = "captured_at")
    private Instant capturedAt;

    protected InspectionPhoto() {}

    static InspectionPhoto create(TreeInspection inspection, String storageReference, Instant capturedAt) {
        InspectionPhoto p = new InspectionPhoto();
        p.inspection = inspection;
        p.storageReference = storageReference;
        p.capturedAt = capturedAt;
        return p;
    }

    public UUID getId() { return id; }
    public TreeInspection getInspection() { return inspection; }
    public String getStorageReference() { return storageReference; }
    public Instant getCapturedAt() { return capturedAt; }
}
