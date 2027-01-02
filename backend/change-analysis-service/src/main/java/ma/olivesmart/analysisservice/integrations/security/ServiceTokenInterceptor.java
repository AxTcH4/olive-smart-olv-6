package ma.olivesmart.analysisservice.integrations.security;

import feign.RequestInterceptor;
import feign.RequestTemplate;
import org.springframework.boot.autoconfigure.condition.ConditionalOnProperty;
import org.springframework.http.HttpHeaders;
import org.springframework.web.context.request.RequestContextHolder;
import org.springframework.web.context.request.ServletRequestAttributes;
import org.springframework.stereotype.Component;

/** Ajoute le jeton de service aux appels Feign vers les autres services. */
@Component
@ConditionalOnProperty(prefix = "olivesmart.security", name = "enabled", havingValue = "true", matchIfMissing = true)
public class ServiceTokenInterceptor implements RequestInterceptor {

    private final ServiceTokenProvider tokenProvider;

    public ServiceTokenInterceptor(ServiceTokenProvider tokenProvider) {
        this.tokenProvider = tokenProvider;
    }

    @Override
    public void apply(RequestTemplate template) {
        if (template.headers().containsKey(HttpHeaders.AUTHORIZATION)) {
            return;
        }
        // Pendant une requête utilisateur, son jeton est relayé : user-service lit l'identité (uid) de l'appelant
        // pour vérifier que la parcelle lui appartient. Le jeton de service ne sert qu'hors requête (RabbitMQ).
        String caller = callerAuthorization();
        template.header(HttpHeaders.AUTHORIZATION, caller != null ? caller : "Bearer " + tokenProvider.token());
    }

    private static String callerAuthorization() {
        if (RequestContextHolder.getRequestAttributes() instanceof ServletRequestAttributes attributes) {
            String value = attributes.getRequest().getHeader(HttpHeaders.AUTHORIZATION);
            if (value != null && value.startsWith("Bearer ")) {
                return value;
            }
        }
        return null;
    }
}
