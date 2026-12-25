package ma.olivesmart.analysisservice;

import ma.olivesmart.analysisservice.infrastructure.client.ParcelClient;
import ma.olivesmart.analysisservice.infrastructure.client.TreeTrackingClient;
import ma.olivesmart.analysisservice.infrastructure.client.stub.StubParcelClient;
import ma.olivesmart.analysisservice.infrastructure.client.stub.StubTreeTrackingClient;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.test.context.ActiveProfiles;

import java.util.UUID;

import static org.assertj.core.api.Assertions.assertThat;

@SpringBootTest
@ActiveProfiles("stub")
class StubProfileTest {

    @Autowired
    private ParcelClient parcelClient;
    @Autowired
    private TreeTrackingClient treeTrackingClient;

    @Test
    void lesStubsRemplacentLesServicesDeDevA() {
        assertThat(parcelClient).isInstanceOf(StubParcelClient.class);
        assertThat(treeTrackingClient).isInstanceOf(StubTreeTrackingClient.class);
        assertThat(parcelClient.getParcel(UUID.randomUUID()).data().geometry()).containsEntry("type", "Polygon");
    }
}
