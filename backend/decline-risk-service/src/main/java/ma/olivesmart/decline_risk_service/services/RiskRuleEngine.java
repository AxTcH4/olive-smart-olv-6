package ma.olivesmart.decline_risk_service.services;

import ma.olivesmart.decline_risk_service.config.RiskRuleProperties;
import ma.olivesmart.decline_risk_service.domains.ChangeIndicators;
import ma.olivesmart.decline_risk_service.domains.RiskStatus;
import org.springframework.stereotype.Component;

import java.time.LocalDate;
import java.util.List;

/**
 * Règles de risque : score de dépérissement, seuils, persistance et ajustement saisonnier.
 * Le résultat est une estimation algorithmique, pas une probabilité de mortalité.
 */
@Component
public class RiskRuleEngine {

    private final RiskRuleProperties properties;

    public RiskRuleEngine(RiskRuleProperties properties) {
        this.properties = properties;
    }

    /** Moyenne pondérée des signaux de perte, corrigée par le coefficient saisonnier, bornée à [0, 1]. */
    public double computeDeclineScore(ChangeIndicators indicators, LocalDate analysisDate) {
        RiskRuleProperties.Weights w = properties.getWeights();
        double totalWeight = w.getChangeScore() + w.getCrownAreaLoss() + w.getVegetationLoss();
        if (totalWeight <= 0) {
            throw new IllegalStateException("Les poids du RiskRuleEngine sont tous nuls.");
        }
        double crownAreaLoss = clamp(-indicators.crownAreaVariation());
        double vegetationLoss = clamp(-indicators.vegetationVariation());
        double score = (w.getChangeScore() * indicators.changeScore()
                + w.getCrownAreaLoss() * crownAreaLoss
                + w.getVegetationLoss() * vegetationLoss) / totalWeight;
        double seasonal = properties.getSeasonalFactors().getOrDefault(analysisDate.getMonthValue(), 1.0);
        return clamp(score * seasonal);
    }

    /**
     * @param score            score de dépérissement de l'analyse courante
     * @param previousStatuses statuts des évaluations précédentes de l'arbre, du plus ancien au plus récent
     */
    public RiskStatus classify(double score, List<RiskStatus> previousStatuses) {
        RiskRuleProperties.Thresholds t = properties.getThresholds();
        if (score < t.getModerate()) {
            return RiskStatus.LOW_RISK;
        }
        if (score < t.getHigh()) {
            return RiskStatus.MODERATE_RISK;
        }
        // persistance : une alerte isolée reste HIGH_RISK, sauf si le score est dans la zone d'alerte forte
        int consecutiveHigh = 1;
        for (int i = previousStatuses.size() - 1; i >= 0 && isHigh(previousStatuses.get(i)); i--) {
            consecutiveHigh++;
        }
        if (score >= t.getStrong() || consecutiveHigh >= properties.getConsecutiveHighForInspection()) {
            return RiskStatus.INSPECTION_REQUIRED;
        }
        return RiskStatus.HIGH_RISK;
    }

    public String rulesVersion() {
        return properties.getRulesVersion();
    }

    private static boolean isHigh(RiskStatus status) {
        return status == RiskStatus.HIGH_RISK || status == RiskStatus.INSPECTION_REQUIRED;
    }

    private static double clamp(double value) {
        return Math.max(0.0, Math.min(1.0, value));
    }
}
