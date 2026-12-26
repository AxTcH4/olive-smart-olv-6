package ma.olivesmart.field_inspection_service.config;

import java.nio.charset.StandardCharsets;
import javax.crypto.SecretKey;
import javax.crypto.spec.SecretKeySpec;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Condition;
import org.springframework.context.annotation.ConditionContext;
import org.springframework.context.annotation.Conditional;
import org.springframework.context.annotation.Configuration;
import org.springframework.core.type.AnnotatedTypeMetadata;
import org.springframework.security.oauth2.jose.jws.MacAlgorithm;
import org.springframework.security.oauth2.jwt.JwtDecoder;
import org.springframework.security.oauth2.jwt.NimbusJwtDecoder;
import org.springframework.util.StringUtils;

/**
 * HS256 verification of the tokens issued by User Service, which exposes no JWK set and no issuer URI.
 * Key and algorithm are built exactly as in the Gateway and User Service: the UTF-8 bytes of the shared secret
 * (environment variable JWT_SECRET) as an HmacSHA256 key, HS256 only, with Spring Security's default validators
 * (signature, exp and nbf with the default clock skew). No issuer or audience check, as in the Gateway.
 * The secret has no default and is never logged.
 */
@Configuration
public class JwtDecoderConfig {

    static final String SECRET_PROPERTY = "olivesmart.security.jwt-secret";

    /** HS256 needs a key of at least 256 bits (RFC 7518, 3.2); User Service cannot sign with a shorter one. */
    static final int MIN_SECRET_BYTES = 32;

    @Bean
    @Conditional(SecretConfigured.class)
    JwtDecoder jwtDecoder(@Value("${" + SECRET_PROPERTY + "}") String secret) {
        return hs256Decoder(secret);
    }

    static JwtDecoder hs256Decoder(String secret) {
        if (secret == null || secret.getBytes(StandardCharsets.UTF_8).length < MIN_SECRET_BYTES) {
            throw new IllegalStateException("JWT_SECRET is too short: HS256 requires at least "
                    + MIN_SECRET_BYTES + " bytes");
        }
        SecretKey key = new SecretKeySpec(secret.getBytes(StandardCharsets.UTF_8), "HmacSHA256");
        return NimbusJwtDecoder.withSecretKey(key).macAlgorithm(MacAlgorithm.HS256).build();
    }

    /** Matches only when a non-blank secret is configured; reads the Environment, never interpolates the value. */
    static class SecretConfigured implements Condition {
        @Override
        public boolean matches(ConditionContext context, AnnotatedTypeMetadata metadata) {
            return StringUtils.hasText(context.getEnvironment().getProperty(SECRET_PROPERTY));
        }
    }
}
