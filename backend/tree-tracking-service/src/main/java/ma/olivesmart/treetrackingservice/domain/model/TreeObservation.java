package ma.olivesmart.treetrackingservice.domain.model;

import jakarta.persistence.*;
import java.util.UUID;
import org.hibernate.type.SqlTypes;
import org.hibernate.annotations.JdbcTypeCode;
import lombok.*;

@Entity
@Table(name = "tree_observations")
@Getter @Setter @NoArgsConstructor
public class TreeObservation {
    @Id @GeneratedValue(strategy = GenerationType.IDENTITY)
    private Long id;

    @ManyToOne(optional = false)
    private Acquisition acquisition;

    @Column(nullable = false, columnDefinition = "TEXT")
    private String crownWkt;

    private double centroidLongitude;
    private double centroidLatitude;

    /** The observationId sent by the producer (UUID). Null for legacy rows. */
    @Column(name = "external_id", unique = true, length = 36)
    @JdbcTypeCode(SqlTypes.CHAR)
    private UUID externalId;

    /** Table 23 columns crown_area and vegetation_indices (JSON text, stored as received). */
    private Double crownArea;
    @Column(columnDefinition = "TEXT")
    private String vegetationIndices;
}