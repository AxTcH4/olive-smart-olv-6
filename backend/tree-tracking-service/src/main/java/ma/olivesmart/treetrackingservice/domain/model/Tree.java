package ma.olivesmart.treetrackingservice.domain.model;

import jakarta.persistence.*;
import lombok.*;
import java.time.LocalDate;

@Entity
@Table(name = "trees")
@Getter @Setter @NoArgsConstructor
public class Tree {
    @Id @GeneratedValue(strategy = GenerationType.UUID)
    private String treeId;

    @Column(nullable = false)
    private Long parcelId;

    @Column(nullable = false)
    private LocalDate firstSeen;

    @Column(nullable = false)
    private LocalDate lastSeen;
}