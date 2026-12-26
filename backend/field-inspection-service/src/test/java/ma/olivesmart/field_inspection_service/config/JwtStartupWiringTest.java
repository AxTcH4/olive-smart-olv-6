package ma.olivesmart.field_inspection_service.config;

import static org.assertj.core.api.Assertions.assertThat;

import java.util.UUID;
import org.junit.jupiter.api.Test;
import org.springframework.boot.test.context.runner.ApplicationContextRunner;
import org.springframework.security.oauth2.jwt.JwtDecoder;

/**
 * The real startup path: property -> Environment -> SecurityStartupGuard and JwtDecoderConfig, with the
 * guard failing the context exactly as it aborts a real startup. Secrets are random per run.
 */
class JwtStartupWiringTest {

    private static final String SECRET = "w-" + UUID.randomUUID() + UUID.randomUUID();

    private final ApplicationContextRunner runner = new ApplicationContextRunner()
            .withUserConfiguration(SecurityStartupGuard.class, JwtDecoderConfig.class);

    @Test void missingSecretAbortsStartup() {
        runner.withPropertyValues("olivesmart.security.enabled=true", "olivesmart.security.jwt-secret=")
                .run(ctx -> {
                    assertThat(ctx).hasFailed();
                    assertThat(ctx.getStartupFailure()).rootCause().isInstanceOf(IllegalStateException.class)
                            .hasMessageContaining("JWT_SECRET");
                });
    }

    @Test void absentSecretPropertyAbortsStartup() {
        runner.withPropertyValues("olivesmart.security.enabled=true").run(ctx -> assertThat(ctx).hasFailed());
    }

    @Test void tooShortSecretAbortsStartupWithoutLeakingIt() {
        String shortSecret = "short-" + UUID.randomUUID().toString().substring(0, 8);
        runner.withPropertyValues("olivesmart.security.enabled=true", "olivesmart.security.jwt-secret=" + shortSecret)
                .run(ctx -> {
                    assertThat(ctx).hasFailed();
                    assertThat(ctx.getStartupFailure()).rootCause().hasMessageContaining("at least 32 bytes")
                            .hasMessageNotContaining(shortSecret);
                });
    }

    @Test void validSecretStartsAndProvidesTheHs256Decoder() {
        runner.withPropertyValues("olivesmart.security.enabled=true", "olivesmart.security.jwt-secret=" + SECRET)
                .run(ctx -> {
                    assertThat(ctx).hasNotFailed().hasSingleBean(JwtDecoder.class);
                    String token = JwtDecoderConfigTest.userServiceToken(SECRET,
                            java.time.Instant.now(), java.time.Instant.now().plusSeconds(3600), null);
                    assertThat(ctx.getBean(JwtDecoder.class).decode(token).getSubject()).isEqualTo("42");
                });
    }

    @Test void noSecretMeansNoDecoderBeanFromThisConfiguration() {
        runner.withPropertyValues("olivesmart.security.enabled=false", "spring.profiles.active=local")
                .run(ctx -> assertThat(ctx).hasNotFailed().doesNotHaveBean(JwtDecoder.class));
    }
}
