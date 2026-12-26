package ma.olivesmart.field_inspection_service.config;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;

import java.time.Instant;
import java.util.UUID;
import ma.olivesmart.field_inspection_service.exceptions.InvalidIdentityException;
import org.junit.jupiter.api.Test;
import org.springframework.security.oauth2.jwt.Jwt;

class AuthenticatedIdentityTest {

    private static Jwt jwt(String subject) {
        Jwt.Builder b = Jwt.withTokenValue("t").header("alg", "HS256").issuedAt(Instant.now())
                .expiresAt(Instant.now().plusSeconds(60)).claim("scope", "x");
        if (subject != null) b.subject(subject);
        return b.build();
    }

    @Test void canonicalUuidIsReturnedAsIs() {
        UUID id = UUID.randomUUID();
        assertThat(AuthenticatedIdentity.fromJwt(jwt(id.toString()))).isEqualTo(id);
        assertThat(AuthenticatedIdentity.fromJwt(jwt(id.toString().toUpperCase()))).isEqualTo(id);
    }

    @Test void noPrincipalMeansNoIdentity() {
        assertThat(AuthenticatedIdentity.fromJwt(null)).isNull();
    }

    @Test void numericSubjectIsRejectedAndNeverTurnedIntoAnotherUuid() {
        assertThatThrownBy(() -> AuthenticatedIdentity.fromJwt(jwt("42"))).isInstanceOf(InvalidIdentityException.class)
                .hasMessageNotContaining("42");
    }

    @Test void missingBlankOrMalformedSubjectIsRejected() {
        for (String s : new String[] {null, "", "  ", "1-1-1-1-1", "x", UUID.randomUUID() + "0"}) {
            assertThatThrownBy(() -> AuthenticatedIdentity.fromJwt(jwt(s))).isInstanceOf(InvalidIdentityException.class);
        }
    }
}
