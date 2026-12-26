package ma.olivesmart.analysisservice.config;

import feign.RequestInterceptor;
import jakarta.servlet.http.HttpServletRequest;
import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Configuration;
import org.springframework.web.context.request.RequestContextHolder;
import org.springframework.web.context.request.ServletRequestAttributes;

/**
 * Forwards the caller's Authorization header on outgoing Feign calls made while handling a request, so
 * user-service (which requires a JWT on GET /api/parcels/{id}) accepts the parcel lookup.
 * Calls made outside a request (asynchronous analysis steps) carry no header, as before.
 */
@Configuration
public class BearerRelayConfig {

    @Bean
    public RequestInterceptor bearerRelayInterceptor() {
        return template -> {
            if (RequestContextHolder.getRequestAttributes() instanceof ServletRequestAttributes attrs) {
                HttpServletRequest request = attrs.getRequest();
                String auth = request.getHeader("Authorization");
                if (auth != null && !template.headers().containsKey("Authorization")) {
                    template.header("Authorization", auth);
                }
            }
        };
    }
}
