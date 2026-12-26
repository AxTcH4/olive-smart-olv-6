package ma.olivesmart.treetrackingservice.infrastructure.repository;

import ma.olivesmart.treetrackingservice.domain.model.Tree;
import org.springframework.data.jpa.repository.JpaRepository;
import java.util.UUID;

import java.util.List;

public interface TreeRepository extends JpaRepository<Tree, String> {
    List<Tree> findByParcelId(Long parcelId);
    List<Tree> findByParcelRef(UUID parcelRef);
}