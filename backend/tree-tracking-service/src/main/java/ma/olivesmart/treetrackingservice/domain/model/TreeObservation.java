package ma.olivesmart.treetrackingservice.domain.model;

import jakarta.persistence.*;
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
}