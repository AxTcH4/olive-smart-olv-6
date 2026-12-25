package ma.olivesmart.decline_risk_service.integrations.security;

import feign.RequestInterceptor;
import feign.RequestTemplate;
import org.springframework.boot.autoconfigure.condition.ConditionalOnProperty;
import org.springframework.http.HttpHeaders;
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
        if (!template.headers().containsKey(HttpHeaders.AUTHORIZATION)) {
            template.header(HttpHeaders.AUTHORIZATION, "Bearer " + tokenProvider.token());
        }
    }
}
