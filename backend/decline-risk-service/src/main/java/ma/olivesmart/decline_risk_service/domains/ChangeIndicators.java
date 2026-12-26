package ma.olivesmart.decline_risk_service.domains;

import java.util.UUID;

/**
 * Indicateurs de changement d'un arbre pour une analyse, tels que reçus de change-analysis-service.
 * reliable = false quand un garde-fou du modèle bloque la décision (image inutilisable, lot suspendu...).
 */
public record ChangeIndicators(
        UUID treeId,
        double changeScore,
        double crownAreaVariation,
        double vegetationVariation,
        boolean reliable,
        String qualityStatus
) {
}
