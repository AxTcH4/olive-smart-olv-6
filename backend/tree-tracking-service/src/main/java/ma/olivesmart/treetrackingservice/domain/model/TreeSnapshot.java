package ma.olivesmart.treetrackingservice.domain.model;

import jakarta.persistence.*;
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
}