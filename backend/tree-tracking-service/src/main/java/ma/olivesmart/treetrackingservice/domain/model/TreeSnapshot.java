package ma.olivesmart.treetrackingservice.domain.model;

import jakarta.persistence.*;
import java.time.Instant;
import java.util.UUID;
import org.hibernate.type.SqlTypes;
import org.hibernate.annotations.JdbcTypeCode;
import lombok.*;

@Entity
@Table(name = "tree_snapshots", uniqueConstraints = @UniqueConstraint(columnNames = {"tree_id", "acquisition_id"}))
@Getter @Setter @NoArgsConstructor
public class TreeSnapshot {
    @Id @GeneratedValue(strategy = GenerationType.IDENTITY)
    private Long id;

    @ManyToOne(optional = false) @JoinColumn(name = "tree_id")
    private Tree tree;

    @ManyToOne(optional = false) @JoinColumn(name = "acquisition_id")
    private Acquisition acquisition;

    @OneToOne(optional = false)
    private TreeObservation observation;

    /** Snapshot id exposed to other services (UUID); generated on first save. */
    @Column(name = "external_id", unique = true, length = 36)
    @JdbcTypeCode(SqlTypes.CHAR)
    private UUID externalId;

    /** Table 23 created_at; null for rows created before the column existed. */
    private Instant createdAt;

    @PrePersist
    void onCreate() {
        if (externalId == null) externalId = UUID.randomUUID();
        if (createdAt == null) createdAt = Instant.now();
    }
}