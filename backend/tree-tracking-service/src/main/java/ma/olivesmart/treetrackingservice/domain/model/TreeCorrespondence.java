package ma.olivesmart.treetrackingservice.domain.model;

import jakarta.persistence.*;
import lombok.*;

@Entity
@Table(name = "tree_correspondences")
@Getter @Setter @NoArgsConstructor
public class TreeCorrespondence {
    @Id @GeneratedValue(strategy = GenerationType.IDENTITY)
    private Long id;

    @ManyToOne(optional = false)
    private Tree tree;

    @ManyToOne(optional = false)
    private TreeObservation observation;

    private double distanceMeters;
    private double crownIou;
    private double matchingScore;
}