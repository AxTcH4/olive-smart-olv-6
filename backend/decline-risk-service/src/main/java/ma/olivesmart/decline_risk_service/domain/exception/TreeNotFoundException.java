package ma.olivesmart.decline_risk_service.domain.exception;

import java.util.UUID;

public class TreeNotFoundException extends RuntimeException {
    public TreeNotFoundException(UUID treeId) {
        super("Arbre inconnu de tree-tracking-service : " + treeId);
    }
}
