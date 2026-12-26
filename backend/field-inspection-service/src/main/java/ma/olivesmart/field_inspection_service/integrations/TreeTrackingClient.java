package ma.olivesmart.field_inspection_service.integrations;

import java.util.UUID;

public interface TreeTrackingClient {
    /** True for 200 (recognised), false only for an explicit 404; anything else throws UpstreamUnavailableException. */
    boolean exists(UUID treeId);
}
