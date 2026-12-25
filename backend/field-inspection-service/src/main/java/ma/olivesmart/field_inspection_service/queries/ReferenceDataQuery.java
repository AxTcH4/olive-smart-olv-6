package ma.olivesmart.field_inspection_service.queries;

import ma.olivesmart.field_inspection_service.dtos.ReferenceDataCriteria;
import ma.olivesmart.field_inspection_service.entities.TreeInspection;
import ma.olivesmart.field_inspection_service.repositories.InspectionRepository;
import jakarta.persistence.criteria.Predicate;
import java.util.ArrayList;
import java.util.List;
import org.springframework.data.domain.Sort;
import org.springframework.data.jpa.domain.Specification;
import org.springframework.stereotype.Component;

/** Read-only query component; neither a service nor an autonomous store (PDF p50). */
@Component
public class ReferenceDataQuery {

    private final InspectionRepository inspections;

    public ReferenceDataQuery(InspectionRepository inspections) {
        this.inspections = inspections;
    }

    /** AND of the non-null criteria; "validated" = every saved inspection (U5, assumption). */
    public List<TreeInspection> findValidated(ReferenceDataCriteria criteria) {
        Specification<TreeInspection> spec = (root, query, cb) -> {
            List<Predicate> ps = new ArrayList<>();
            if (criteria != null) {
                if (criteria.treeId() != null) ps.add(cb.equal(root.get("treeId"), criteria.treeId()));
                if (criteria.confirmedCondition() != null)
                    ps.add(cb.equal(root.get("confirmedCondition"), criteria.confirmedCondition()));
                if (criteria.from() != null) ps.add(cb.greaterThanOrEqualTo(root.get("inspectedAt"), criteria.from()));
                if (criteria.to() != null) ps.add(cb.lessThanOrEqualTo(root.get("inspectedAt"), criteria.to()));
            }
            return cb.and(ps.toArray(new Predicate[0]));
        };
        return inspections.findAll(spec, Sort.by(Sort.Direction.DESC, "inspectedAt"));
    }
}
