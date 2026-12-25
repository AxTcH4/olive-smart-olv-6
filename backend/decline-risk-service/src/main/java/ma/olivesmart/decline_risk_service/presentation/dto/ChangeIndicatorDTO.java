package ma.olivesmart.decline_risk_service.presentation.dto;

import jakarta.validation.constraints.DecimalMax;
import jakarta.validation.constraints.DecimalMin;
import jakarta.validation.constraints.NotNull;

import java.util.UUID;

/**
 * Indicateurs de changement d'un arbre, transmis par change-analysis-service.
 * reliable = false quand un garde-fou du modèle bloque la décision (image inutilisable, lot suspendu...).
 */
public record ChangeIndicatorDTO(
        @NotNull UUID treeId,
        @NotNull @DecimalMin("0.0") @DecimalMax("1.0") Double changeScore,
        @NotNull Double crownAreaVariation,
        @NotNull Double vegetationVariation,
        Boolean reliable,
        String qualityStatus
) {
    public boolean isReliable() {
        return reliable == null || reliable;
    }
}
