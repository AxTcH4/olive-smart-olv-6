package ma.olivesmart.decline_risk_service.config;

import ma.olivesmart.decline_risk_service.services.RiskRuleEngine;
import lombok.Getter;
import lombok.Setter;
import org.springframework.boot.context.properties.ConfigurationProperties;

import java.util.HashMap;
import java.util.Map;

/**
 * Paramètres du RiskRuleEngine (application.yaml, préfixe olivesmart.risk).
 * Les valeurs par défaut viennent de la calibration du Siamese v2 sur la Validation OQDS ;
 * elles devront être recalibrées avec les inspections terrain (données de référence, BF16).
 */
@Getter
@Setter
@ConfigurationProperties(prefix = "olivesmart.risk")
public class RiskRuleProperties {

    /** Version des règles, à changer à chaque modification des paramètres (traçabilité). */
    private String rulesVersion = "v1";

    private Weights weights = new Weights();
    private Thresholds thresholds = new Thresholds();

    /** Nombre d'évaluations HIGH_RISK consécutives avant INSPECTION_REQUIRED. */
    private int consecutiveHighForInspection = 2;

    /** Coefficient appliqué au score selon le mois de l'analyse (1 à 12). Mois absent : 1.0. */
    private Map<Integer, Double> seasonalFactors = new HashMap<>();

    @Getter
    @Setter
    public static class Weights {
        private double changeScore = 1.0;
        private double crownAreaLoss = 0.0;
        private double vegetationLoss = 0.0;
    }

    @Getter
    @Setter
    public static class Thresholds {
        /** Bas de la bande d'incertitude G3 du modèle. */
        private double moderate = 0.5063;
        /** Seuil de décision du modèle (F1 maximal en Validation). */
        private double high = 0.7185;
        /** Haut de la bande G3 : alerte forte, précision 0,72 en Test. */
        private double strong = 0.9308;
    }
}
