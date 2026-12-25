package ma.olivesmart.decline_risk_service.services;

import ma.olivesmart.decline_risk_service.config.RiskRuleProperties;
import ma.olivesmart.decline_risk_service.domains.ChangeIndicators;
import ma.olivesmart.decline_risk_service.domains.RiskStatus;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;

import java.time.LocalDate;
import java.util.List;
import java.util.UUID;

import static ma.olivesmart.decline_risk_service.domains.RiskStatus.*;
import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.within;

class RiskRuleEngineTest {

    private RiskRuleProperties properties;
    private RiskRuleEngine engine;

    @BeforeEach
    void setUp() {
        properties = new RiskRuleProperties();
        engine = new RiskRuleEngine(properties);
    }

    private static ChangeIndicators indicators(double changeScore, double area, double vegetation) {
        return new ChangeIndicators(UUID.randomUUID(), changeScore, area, vegetation, true, "NO_ALERT");
    }

    @Test
    void parDefautLeScoreEstCeluiDuModele() {
        double score = engine.computeDeclineScore(indicators(0.8, -1.0, -0.2), LocalDate.of(2026, 6, 1));
        assertThat(score).isCloseTo(0.8, within(1e-9));
    }

    @Test
    void lesPoidsCombinentLesPertes() {
        properties.getWeights().setCrownAreaLoss(1.0);
        double score = engine.computeDeclineScore(indicators(0.4, -0.6, 0.1), LocalDate.of(2026, 6, 1));
        assertThat(score).isCloseTo((0.4 + 0.6) / 2, within(1e-9));
    }

    @Test
    void leCoefficientSaisonnierEstApplique() {
        properties.getSeasonalFactors().put(8, 0.5);
        assertThat(engine.computeDeclineScore(indicators(0.8, 0, 0), LocalDate.of(2026, 8, 15))).isCloseTo(0.4, within(1e-9));
        assertThat(engine.computeDeclineScore(indicators(0.8, 0, 0), LocalDate.of(2026, 9, 15))).isCloseTo(0.8, within(1e-9));
    }

    @Test
    void seuilsDeClassification() {
        assertThat(engine.classify(0.30, List.of())).isEqualTo(LOW_RISK);
        assertThat(engine.classify(0.60, List.of())).isEqualTo(MODERATE_RISK);
        assertThat(engine.classify(0.80, List.of())).isEqualTo(HIGH_RISK);
    }

    @Test
    void uneAlerteIsoleeNeDeclenchePasDInspection() {
        assertThat(engine.classify(0.80, List.of(LOW_RISK, MODERATE_RISK))).isEqualTo(HIGH_RISK);
    }

    @Test
    void uneAlertePersistanteDeclencheUneInspection() {
        assertThat(engine.classify(0.80, List.of(LOW_RISK, HIGH_RISK))).isEqualTo(INSPECTION_REQUIRED);
    }

    @Test
    void uneAlerteForteDeclencheUneInspectionDesLaPremiereFois() {
        assertThat(engine.classify(0.95, List.of())).isEqualTo(INSPECTION_REQUIRED);
    }

    @Test
    void laPersistanceEstConfigurable() {
        properties.setConsecutiveHighForInspection(3);
        List<RiskStatus> history = List.of(HIGH_RISK);
        assertThat(engine.classify(0.80, history)).isEqualTo(HIGH_RISK);
        assertThat(engine.classify(0.80, List.of(HIGH_RISK, HIGH_RISK))).isEqualTo(INSPECTION_REQUIRED);
    }
}
