package ma.olivesmart.treetrackingservice.domain.model;

import jakarta.persistence.*;
import org.hibernate.type.SqlTypes;
import org.hibernate.annotations.JdbcTypeCode;
import lombok.*;
import java.time.LocalDate;
import java.util.UUID;

@Entity
@Table(name = "trees")
@Getter @Setter @NoArgsConstructor
public class Tree {
    @Id @GeneratedValue(strategy = GenerationType.UUID)
    private String treeId;

    /** Legacy numeric parcel reference; null for trees created through the UUID contract (see {@link #parcelRef}). */
    private Long parcelId;

    /** External parcel reference as a UUID (PDF 5.3 examples). Null for legacy rows. */
    @Column(name = "parcel_ref", length = 36)
    @JdbcTypeCode(SqlTypes.CHAR)
    private UUID parcelRef;

    @Column(nullable = false)
    private LocalDate firstSeen;

    @Column(nullable = false)
    private LocalDate lastSeen;
}