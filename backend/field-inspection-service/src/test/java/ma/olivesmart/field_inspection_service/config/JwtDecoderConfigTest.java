package ma.olivesmart.field_inspection_service.config;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;

import com.nimbusds.jose.JOSEException;
import com.nimbusds.jose.JWSAlgorithm;
import com.nimbusds.jose.JWSHeader;
import com.nimbusds.jose.crypto.MACSigner;
import com.nimbusds.jose.jwk.source.ImmutableSecret;
import com.nimbusds.jwt.JWTClaimsSet;
import com.nimbusds.jwt.PlainJWT;
import com.nimbusds.jwt.SignedJWT;
import java.nio.charset.StandardCharsets;
import java.time.Instant;
import java.util.Date;
import java.util.List;
import java.util.UUID;
import javax.crypto.SecretKey;
import javax.crypto.spec.SecretKeySpec;
import org.junit.jupiter.api.Test;
import org.springframework.security.oauth2.jose.jws.MacAlgorithm;
import org.springframework.security.oauth2.jwt.BadJwtException;
import org.springframework.security.oauth2.jwt.Jwt;
import org.springframework.security.oauth2.jwt.JwtClaimsSet;
import org.springframework.security.oauth2.jwt.JwtDecoder;
import org.springframework.security.oauth2.jwt.JwtEncoderParameters;
import org.springframework.security.oauth2.jwt.JwsHeader;
import org.springframework.security.oauth2.jwt.NimbusJwtEncoder;

/**
 * HS256 verification against tokens built the way User Service builds them (NimbusJwtEncoder over an
 * ImmutableSecret of the UTF-8 secret bytes as HmacSHA256, header HS256, issuer/subject/email/roles claims).
 * The secrets are random per run: no secret-like literal is committed.
 */
public class JwtDecoderConfigTest {

    static final String SECRET = "t-" + UUID.randomUUID() + UUID.randomUUID();
    static final String OTHER_SECRET = "o-" + UUID.randomUUID() + UUID.randomUUID();

    private final JwtDecoder decoder = JwtDecoderConfig.hs256Decoder(SECRET);

    /** Same construction and claims as user-service JwtService.generateToken. */
    public static String userServiceToken(String secret, Instant issuedAt, Instant expiresAt, Instant notBefore) {
        SecretKey key = new SecretKeySpec(secret.getBytes(StandardCharsets.UTF_8), "HmacSHA256");
        NimbusJwtEncoder encoder = new NimbusJwtEncoder(new ImmutableSecret<>(key));
        JwtClaimsSet.Builder claims = JwtClaimsSet.builder()
                .issuer("olivesmart-user-service")
                .subject("42")
                .issuedAt(issuedAt)
                .expiresAt(expiresAt)
                .claim("email", "inspector@example.test")
                .claim("roles", List.of("INSPECTOR"));
        if (notBefore != null) claims.notBefore(notBefore);
        return encoder.encode(JwtEncoderParameters.from(JwsHeader.with(MacAlgorithm.HS256).build(), claims.build()))
                .getTokenValue();
    }

    static String validToken(String secret) {
        Instant now = Instant.now();
        return userServiceToken(secret, now, now.plusSeconds(3600), null);
    }

    @Test void validHs256TokenSignedWithTheSharedSecretIsAccepted() {
        Jwt jwt = decoder.decode(validToken(SECRET));
        assertThat(jwt.getSubject()).isEqualTo("42");
        // The issuer is a plain string, not a URL: Jwt.getIssuer() cannot convert it, so read the raw claim.
        assertThat(jwt.getClaimAsString("iss")).isEqualTo("olivesmart-user-service");
        assertThat(jwt.getClaimAsString("email")).isEqualTo("inspector@example.test");
        assertThat(jwt.getClaimAsStringList("roles")).containsExactly("INSPECTOR");
        assertThat(jwt.getHeaders()).containsEntry("alg", "HS256");
    }

    @Test void invalidSignatureIsRejected() {
        assertThatThrownBy(() -> decoder.decode(validToken(OTHER_SECRET))).isInstanceOf(BadJwtException.class);
        String token = validToken(SECRET);
        String tampered = token.substring(0, token.length() - 4) + (token.endsWith("AAAA") ? "BBBB" : "AAAA");
        assertThatThrownBy(() -> decoder.decode(tampered)).isInstanceOf(BadJwtException.class);
    }

    @Test void expiredTokenIsRejected() {
        Instant now = Instant.now();
        String expired = userServiceToken(SECRET, now.minusSeconds(900), now.minusSeconds(600), null);
        assertThatThrownBy(() -> decoder.decode(expired)).isInstanceOf(BadJwtException.class)
                .hasMessageContaining("expired");
    }

    @Test void notYetValidTokenIsRejected() {
        Instant now = Instant.now();
        String early = userServiceToken(SECRET, now, now.plusSeconds(3600), now.plusSeconds(600));
        assertThatThrownBy(() -> decoder.decode(early)).isInstanceOf(BadJwtException.class);
    }

    @Test void onlyHs256IsAccepted() throws JOSEException {
        JWTClaimsSet claims = new JWTClaimsSet.Builder().subject("42")
                .expirationTime(Date.from(Instant.now().plusSeconds(3600))).build();
        SignedJWT hs384 = new SignedJWT(new JWSHeader(JWSAlgorithm.HS384), claims);
        hs384.sign(new MACSigner(SECRET.getBytes(StandardCharsets.UTF_8)));
        assertThatThrownBy(() -> decoder.decode(hs384.serialize())).isInstanceOf(BadJwtException.class);
    }

    @Test void unsignedAlgNoneTokenIsRejected() {
        JWTClaimsSet claims = new JWTClaimsSet.Builder().subject("42")
                .expirationTime(Date.from(Instant.now().plusSeconds(3600))).build();
        String unsigned = new PlainJWT(claims).serialize();
        assertThatThrownBy(() -> decoder.decode(unsigned)).isInstanceOf(BadJwtException.class);
    }

    @Test void garbageIsRejected() {
        assertThatThrownBy(() -> decoder.decode("garbage")).isInstanceOf(BadJwtException.class);
    }

    @Test void shortSecretIsRefusedAndTheMessageNeverContainsIt() {
        String shortSecret = "short-" + UUID.randomUUID().toString().substring(0, 8);
        assertThatThrownBy(() -> JwtDecoderConfig.hs256Decoder(shortSecret))
                .isInstanceOf(IllegalStateException.class)
                .hasMessageContaining("at least 32 bytes")
                .hasMessageNotContaining(shortSecret);
        assertThatThrownBy(() -> JwtDecoderConfig.hs256Decoder(null)).isInstanceOf(IllegalStateException.class);
    }

    @Test void keyIsTheUtf8BytesOfTheSecretNotAnyDecodedForm() {
        // A secret that is valid Base64 must still be used as raw text, exactly like the Gateway and User Service.
        String base64Looking = "QUJDREVGR0hJSktMTU5PUFFSU1RVVldYWVowMTIzNDU2Nzg5";
        Instant now = Instant.now();
        String token = userServiceToken(base64Looking, now, now.plusSeconds(3600), null);
        assertThat(JwtDecoderConfig.hs256Decoder(base64Looking).decode(token).getSubject()).isEqualTo("42");
    }
}
