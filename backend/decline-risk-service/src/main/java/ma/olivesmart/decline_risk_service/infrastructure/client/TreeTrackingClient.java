package ma.olivesmart.decline_risk_service.infrastructure.client;

import org.springframework.cloud.openfeign.FeignClient;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;

import java.util.UUID;

@FeignClient(name = "tree-tracking-service", primary = false)
public interface TreeTrackingClient {

    @GetMapping("/api/trees/{treeId}")
    RemoteApiResponse<TreeDTO> getTree(@PathVariable("treeId") UUID treeId);
}
