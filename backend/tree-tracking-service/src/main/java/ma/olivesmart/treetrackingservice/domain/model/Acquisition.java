package ma.olivesmart.treetrackingservice.domain.model;

import jakarta.persistence.*;
import lombok.Getter;
import lombok.NoArgsConstructor;
import lombok.Setter;
import org.hibernate.annotations.JdbcTypeCode;
import org.hibernate.type.SqlTypes;

import java.time.LocalDate;
import java.util.UUID;

@Entity
@Table(name = "acquisitions", uniqueConstraints = @UniqueConstraint(columnNames = {"parcel_id", "acquisition_date"}))
@Getter @Setter @NoArgsConstructor
public class Acquisition {
    @Id @GeneratedValue(strategy = GenerationType.IDENTITY)
    private Long id;

    /**
     * Legacy numeric parcel reference (POST /api/tracking/match). Nullable for acquisitions that were registered
     * through the UUID contract (Table 29 / ObservationBatchRequest), which carry {@link #parcelRef} instead.
     * Databases created before this column became optional keep their NOT NULL constraint until altered.
     */
    @Column(name = "parcel_id")
    private Long parcelId;

    @Column(name = "acquisition_date", nullable = false)
    private LocalDate acquisitionDate;

    /** The acquisitionId used by the other services (UUID, PDF section 5.3). Null for legacy rows. */
    @Column(name = "external_id", unique = true, length = 36)
    @JdbcTypeCode(SqlTypes.CHAR)
    private UUID externalId;

    /** External parcel reference as a UUID (PDF 5.3 examples). Null for legacy rows. */
    @Column(name = "parcel_ref", length = 36)
    @JdbcTypeCode(SqlTypes.CHAR)
    private UUID parcelRef;

    /** Acquisition metadata columns of Table 23. */
    private String source;
    private String sourceReference;
    private String imageReference;
}
