package ma.olivesmart.field_inspection_service.config;

import ma.olivesmart.field_inspection_service.exceptions.ErrorCodes;
import ma.olivesmart.contract.ApiResponse;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Configuration;
import org.springframework.http.HttpStatus;
import org.springframework.http.MediaType;
import org.springframework.security.config.Customizer;
import org.springframework.security.config.annotation.web.builders.HttpSecurity;
import org.springframework.security.config.annotation.web.configurers.AbstractHttpConfigurer;
import org.springframework.security.config.http.SessionCreationPolicy;
import org.springframework.security.web.AuthenticationEntryPoint;
import org.springframework.security.web.SecurityFilterChain;
import org.springframework.security.web.access.AccessDeniedHandler;
import tools.jackson.databind.ObjectMapper;

/**
 * JWT bearer resource server (U1, Option B). Authentication only: no role rules (403 unspecified),
 * identity (createdBy/inspectorId) is read from the UUID subject (AuthenticatedIdentity); no internal service authentication. Those remain blockers.
 */
@Configuration
public class SecurityConfig {

    @Bean
    SecurityFilterChain securityFilterChain(HttpSecurity http, ObjectMapper mapper,
                                            @Value("${olivesmart.security.enabled:true}") boolean enabled) throws Exception {
        http.csrf(AbstractHttpConfigurer::disable)
            .sessionManagement(s -> s.sessionCreationPolicy(SessionCreationPolicy.STATELESS));
        if (!enabled) {
            http.authorizeHttpRequests(a -> a.anyRequest().permitAll());
            return http.build();
        }
        AuthenticationEntryPoint entry = (req, res, ex) ->
                write(mapper, res, HttpStatus.UNAUTHORIZED, "Authentication required", ErrorCodes.UNAUTHENTICATED);
        AccessDeniedHandler denied = (req, res, ex) ->
                write(mapper, res, HttpStatus.FORBIDDEN, "Access denied", "FORBIDDEN");
        http.authorizeHttpRequests(a -> a
                        .requestMatchers("/actuator/health", "/actuator/health/**", "/swagger-ui.html", "/swagger-ui/**", "/v3/api-docs/**").permitAll()
                        .anyRequest().authenticated())
            .oauth2ResourceServer(o -> o.jwt(Customizer.withDefaults())
                    .authenticationEntryPoint(entry).accessDeniedHandler(denied))
            .exceptionHandling(e -> e.authenticationEntryPoint(entry).accessDeniedHandler(denied));
        return http.build();
    }

    private static void write(ObjectMapper mapper, jakarta.servlet.http.HttpServletResponse res, HttpStatus status,
                              String message, String code) throws java.io.IOException {
        res.setStatus(status.value());
        res.setContentType(MediaType.APPLICATION_JSON_VALUE);
        res.getWriter().write(mapper.writeValueAsString(ApiResponse.failure(message, code)));
    }
}
