package ma.olivesmart.decline_risk_service.infrastructure.client;

import java.util.UUID;

/** Données d'un arbre fournies par tree-tracking-service (champs utiles à l'évaluation). */
public record TreeDTO(
        UUID id,
        UUID parcelId,
        Double representativeLatitude,
        Double representativeLongitude,
        String status
) {
}
