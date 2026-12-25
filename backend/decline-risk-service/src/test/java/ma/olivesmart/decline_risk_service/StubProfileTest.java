package ma.olivesmart.decline_risk_service;

import ma.olivesmart.decline_risk_service.infrastructure.client.StubTreeTrackingClient;
import ma.olivesmart.decline_risk_service.infrastructure.client.TreeTrackingClient;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.test.context.ActiveProfiles;

import static org.assertj.core.api.Assertions.assertThat;

@SpringBootTest
@ActiveProfiles("stub")
class StubProfileTest {

    @Autowired
    private TreeTrackingClient treeTrackingClient;

    @Test
    void leStubRemplaceTreeTracking() {
        assertThat(treeTrackingClient).isInstanceOf(StubTreeTrackingClient.class);
    }
}
