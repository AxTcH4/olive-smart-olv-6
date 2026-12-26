package ma.olivesmart.field_inspection_service.config;

import java.util.UUID;
import java.util.regex.Pattern;
import ma.olivesmart.field_inspection_service.exceptions.InvalidIdentityException;
import org.springframework.security.oauth2.jwt.Jwt;

/**
 * Reads the user identity (createdBy / inspectorId) from the JWT subject. The persisted columns are UUIDs, so the
 * subject must be a canonical UUID: a numeric or otherwise different value is rejected, never converted, and no
 * identity is ever generated. Only the canonical 8-4-4-4-12 form is accepted (UUID.fromString alone would also
 * silently accept shapes like "1-1-1-1-1").
 */
public final class AuthenticatedIdentity {

    private static final Pattern CANONICAL_UUID =
            Pattern.compile("^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$");

    private AuthenticatedIdentity() {}

    /**
     * @param jwt the authenticated principal; null only when security is switched off (no identity exists then,
     *            the columns stay null). With security on, every request reaching a controller has a Jwt.
     */
    public static UUID fromJwt(Jwt jwt) {
        if (jwt == null) return null;
        String subject = jwt.getSubject();
        if (subject == null || subject.isBlank()) {
            throw new InvalidIdentityException("The token has no subject: user identity is required");
        }
        if (!CANONICAL_UUID.matcher(subject).matches()) {
            throw new InvalidIdentityException("The token subject is not a UUID: user identity cannot be recorded");
        }
        return UUID.fromString(subject);
    }
}
