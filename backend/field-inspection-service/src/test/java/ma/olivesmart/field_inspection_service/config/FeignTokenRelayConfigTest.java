package ma.olivesmart.field_inspection_service.config;

import static org.assertj.core.api.Assertions.assertThat;

import feign.RequestTemplate;
import org.junit.jupiter.api.AfterEach;
import org.junit.jupiter.api.Test;
import org.springframework.http.HttpHeaders;
import org.springframework.mock.web.MockHttpServletRequest;
import org.springframework.web.context.request.RequestContextHolder;
import org.springframework.web.context.request.ServletRequestAttributes;

class FeignTokenRelayConfigTest {

    private final feign.RequestInterceptor relay = new FeignTokenRelayConfig().bearerTokenRelay();

    @AfterEach
    void clear() {
        RequestContextHolder.resetRequestAttributes();
    }

    @Test
    void relaysTheCallerBearerToken() {
        MockHttpServletRequest request = new MockHttpServletRequest();
        request.addHeader(HttpHeaders.AUTHORIZATION, "Bearer abc.def.ghi");
        RequestContextHolder.setRequestAttributes(new ServletRequestAttributes(request));
        RequestTemplate template = new RequestTemplate();
        relay.apply(template);
        assertThat(template.headers().get(HttpHeaders.AUTHORIZATION)).containsExactly("Bearer abc.def.ghi");
    }

    @Test
    void addsNothingOutsideAnHttpRequest() {
        RequestTemplate template = new RequestTemplate();
        relay.apply(template);
        assertThat(template.headers()).doesNotContainKey(HttpHeaders.AUTHORIZATION);
    }
}
