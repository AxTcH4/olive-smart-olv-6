package ma.olivesmart.field_inspection_service.integrations.clients;

import ma.olivesmart.field_inspection_service.exceptions.UpstreamUnavailableException;
import ma.olivesmart.field_inspection_service.integrations.TreeTrackingClient;
import feign.FeignException;
import java.util.UUID;
import org.springframework.stereotype.Component;

@Component
public class FeignTreeTrackingClient implements TreeTrackingClient {

    private final TreeTrackingFeignApi api;

    public FeignTreeTrackingClient(TreeTrackingFeignApi api) {
        this.api = api;
    }

    @Override
    public boolean exists(UUID treeId) {
        try (feign.Response response = api.history(treeId)) {
            if (response.status() >= 200 && response.status() < 300) return true;
            throw new UpstreamUnavailableException("Tree Tracking returned status " + response.status(), null);
        } catch (FeignException.NotFound e) {
            return false;
        } catch (UpstreamUnavailableException e) {
            throw e;
        } catch (RuntimeException e) { // other statuses, timeouts, connection failures, no instance in discovery
            throw new UpstreamUnavailableException("Tree Tracking is unavailable", e);
        }
    }
}
