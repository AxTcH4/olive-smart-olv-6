package ma.olivesmart.decline_risk_service.integrations.security;

import com.nimbusds.jose.jwk.source.ImmutableSecret;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.security.oauth2.jose.jws.MacAlgorithm;
import org.springframework.security.oauth2.jwt.JwsHeader;
import org.springframework.security.oauth2.jwt.JwtClaimsSet;
import org.springframework.security.oauth2.jwt.JwtEncoder;
import org.springframework.security.oauth2.jwt.JwtEncoderParameters;
import org.springframework.security.oauth2.jwt.NimbusJwtEncoder;
import org.springframework.stereotype.Component;

import javax.crypto.spec.SecretKeySpec;
import java.nio.charset.StandardCharsets;
import java.time.Duration;
import java.time.Instant;
import java.util.List;

/**
 * Jeton de service court (rôle SERVICE), signé avec JWT_SECRET : les appels lancés hors d'une requête
 * utilisateur (consommateur RabbitMQ) s'authentifient auprès des autres services.
 */
@Component
public class ServiceTokenProvider {

    static final String SERVICE_NAME = "decline-risk-service";
    private static final Duration VALIDITY = Duration.ofMinutes(5);
    private static final Duration RENEW_BEFORE = Duration.ofMinutes(1);

    private final JwtEncoder encoder;
    private String token;
    private Instant expiresAt = Instant.EPOCH;

    public ServiceTokenProvider(@Value("${jwt.secret}") String secret) {
        SecretKeySpec key = new SecretKeySpec(secret.getBytes(StandardCharsets.UTF_8), "HmacSHA256");
        this.encoder = new NimbusJwtEncoder(new ImmutableSecret<>(key));
    }

    public synchronized String token() {
        Instant now = Instant.now();
        if (token == null || now.isAfter(expiresAt.minus(RENEW_BEFORE))) {
            expiresAt = now.plus(VALIDITY);
            JwtClaimsSet claims = JwtClaimsSet.builder()
                    .issuer("olivesmart-" + SERVICE_NAME)
                    .subject(SERVICE_NAME)
                    .issuedAt(now)
                    .expiresAt(expiresAt)
                    .claim("roles", List.of("SERVICE"))
                    .build();
            token = encoder.encode(JwtEncoderParameters.from(JwsHeader.with(MacAlgorithm.HS256).build(), claims)).getTokenValue();
        }
        return token;
    }
}
