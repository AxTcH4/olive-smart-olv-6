package ma.olivesmart.decline_risk_service.domains;

/**
 * Niveau de risque algorithmique. Ce n'est pas un diagnostic : l'état réel de l'arbre
 * (SAIN, STRESSE, MORT) est confirmé par l'inspection terrain.
 */
public enum RiskStatus {
    LOW_RISK,
    MODERATE_RISK,
    HIGH_RISK,
    INSPECTION_REQUIRED
}
