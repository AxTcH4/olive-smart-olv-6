package ma.olivesmart.field_inspection_service.config;

import java.util.Arrays;
import java.util.List;
import java.util.Set;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.beans.factory.InitializingBean;
import org.springframework.core.env.Environment;
import org.springframework.stereotype.Component;

/**
 * Refuses to start with an insecure or incomplete security configuration.
 * Insecure mode is reachable only with the "local" or "test" profile alone plus an explicit flag.
 * This guard does NOT make the service compliant with the security requirements (403, identity, internal auth remain open).
 */
@Component
public class SecurityStartupGuard implements InitializingBean {

    private static final Logger log = LoggerFactory.getLogger(SecurityStartupGuard.class);
    static final Set<String> PRODUCTION = Set.of("prod", "production"); // ASSUMPTION: names
    static final Set<String> INSECURE_ALLOWED = Set.of("local", "test");

    private final Environment env;

    public SecurityStartupGuard(Environment env) {
        this.env = env;
    }

    @Override
    public void afterPropertiesSet() {
        validate(env.getProperty("olivesmart.security.enabled"),
                List.of(env.getActiveProfiles()),
                env.getProperty("spring.security.oauth2.resourceserver.jwt.jwk-set-uri"),
                env.getProperty("spring.security.oauth2.resourceserver.jwt.issuer-uri"));
        if ("false".equalsIgnoreCase(env.getProperty("olivesmart.security.enabled", "true").trim())) {
            log.warn("##### SECURITY DISABLED (profile {}) - never use outside local development #####",
                    Arrays.toString(env.getActiveProfiles()));
        }
    }

    /** Pure, testable rule set. Throws IllegalStateException to abort startup. */
    static void validate(String enabledRaw, List<String> profiles, String jwkSetUri, String issuerUri) {
        boolean prod = profiles.stream().anyMatch(PRODUCTION::contains);
        boolean insecureOk = profiles.stream().anyMatch(INSECURE_ALLOWED::contains);
        String raw = enabledRaw == null || enabledRaw.isBlank() ? "true" : enabledRaw.trim();
        if (!raw.equalsIgnoreCase("true") && !raw.equalsIgnoreCase("false")) {
            throw new IllegalStateException("olivesmart.security.enabled must be 'true' or 'false', got: " + raw);
        }
        boolean enabled = raw.equalsIgnoreCase("true");
        if (insecureOk && prod) {
            throw new IllegalStateException("Profiles local/test cannot be combined with a production profile");
        }
        if (!enabled) {
            if (prod) throw new IllegalStateException("Security cannot be disabled while a production profile is active");
            if (!insecureOk) throw new IllegalStateException("Security can only be disabled under the 'local' or 'test' profile");
            return;
        }
        boolean hasSource = (jwkSetUri != null && !jwkSetUri.isBlank()) || (issuerUri != null && !issuerUri.isBlank());
        if (!hasSource) {
            throw new IllegalStateException("Security is enabled but no JWT verification source is configured "
                    + "(jwk-set-uri or issuer-uri)");
        }
    }
}
