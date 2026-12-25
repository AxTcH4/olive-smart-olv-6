package ma.olivesmart.decline_risk_service.domain.exception;

import java.util.UUID;

/** Rapport, UC-04 : l'arbre existe mais n'appartient pas à la parcelle de l'analyse. */
public class InconsistentTreeReferenceException extends RuntimeException {
    public InconsistentTreeReferenceException(UUID treeId, UUID treeParcelId, UUID analysisParcelId) {
        super("L'arbre " + treeId + " appartient à la parcelle " + treeParcelId
                + ", pas à la parcelle de l'analyse " + analysisParcelId + ".");
    }
}
