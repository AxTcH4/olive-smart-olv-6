package ma.olivesmart.treetrackingservice.domain.model;

import jakarta.persistence.*;
import lombok.*;
import java.time.LocalDate;

@Entity
@Table(name = "acquisitions", uniqueConstraints = @UniqueConstraint(columnNames = {"parcel_id", "acquisition_date"}))
@Getter @Setter @NoArgsConstructor
public class Acquisition {
    @Id @GeneratedValue(strategy = GenerationType.IDENTITY)
    private Long id;

    @Column(name = "parcel_id", nullable = false)
    private Long parcelId;

    @Column(name = "acquisition_date", nullable = false)
    private LocalDate acquisitionDate;
}