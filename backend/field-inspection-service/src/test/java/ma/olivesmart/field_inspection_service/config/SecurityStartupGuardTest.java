package ma.olivesmart.field_inspection_service.config;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatCode;
import static org.assertj.core.api.Assertions.assertThatThrownBy;

import java.util.List;
import org.junit.jupiter.api.Test;

class SecurityStartupGuardTest {

    private static final String JWKS = "https://issuer.example/jwks";

    @Test void case1_insecureWithProdProfileIsRefused() {
        assertThatThrownBy(() -> SecurityStartupGuard.validate("false", List.of("prod"), null, null))
                .isInstanceOf(IllegalStateException.class).hasMessageContaining("production");
        assertThatThrownBy(() -> SecurityStartupGuard.validate("false", List.of("production"), JWKS, null))
                .isInstanceOf(IllegalStateException.class);
    }

    @Test void case2_enabledWithoutVerificationSourceIsRefused() {
        assertThatThrownBy(() -> SecurityStartupGuard.validate("true", List.of(), null, null))
                .isInstanceOf(IllegalStateException.class).hasMessageContaining("verification source");
        assertThatThrownBy(() -> SecurityStartupGuard.validate(null, List.of("prod"), " ", ""))
                .isInstanceOf(IllegalStateException.class);
    }

    @Test void case3_insecureWithoutLocalOrTestIsRefused() {
        assertThatThrownBy(() -> SecurityStartupGuard.validate("false", List.of(), null, null))
                .isInstanceOf(IllegalStateException.class).hasMessageContaining("local");
        assertThatThrownBy(() -> SecurityStartupGuard.validate("false", List.of("dev"), null, null))
                .isInstanceOf(IllegalStateException.class);
    }

    @Test void case4_localOrTestCombinedWithProductionIsRefused() {
        assertThatThrownBy(() -> SecurityStartupGuard.validate("true", List.of("local", "prod"), JWKS, null))
                .isInstanceOf(IllegalStateException.class);
        assertThatThrownBy(() -> SecurityStartupGuard.validate("true", List.of("test", "production"), JWKS, null))
                .isInstanceOf(IllegalStateException.class);
    }

    @Test void case5_unparseableFlagIsRefusedNotReadAsFalse() {
        assertThatThrownBy(() -> SecurityStartupGuard.validate("maybe", List.of("local"), null, null))
                .isInstanceOf(IllegalStateException.class).hasMessageContaining("maybe");
        assertThatThrownBy(() -> SecurityStartupGuard.validate("0", List.of("prod"), JWKS, null))
                .isInstanceOf(IllegalStateException.class);
    }

    @Test void permittedStartups() {
        assertThatCode(() -> SecurityStartupGuard.validate("false", List.of("local"), null, null)).doesNotThrowAnyException();
        assertThatCode(() -> SecurityStartupGuard.validate("false", List.of("test"), null, null)).doesNotThrowAnyException();
        assertThatCode(() -> SecurityStartupGuard.validate("true", List.of("prod"), JWKS, null)).doesNotThrowAnyException();
        assertThatCode(() -> SecurityStartupGuard.validate(null, List.of(), null, "https://issuer.example")).doesNotThrowAnyException();
        assertThat(SecurityStartupGuard.PRODUCTION).contains("prod", "production");
    }
}
