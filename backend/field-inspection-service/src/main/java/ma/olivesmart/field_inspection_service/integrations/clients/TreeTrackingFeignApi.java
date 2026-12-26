package ma.olivesmart.field_inspection_service.integrations.clients;

import java.util.UUID;
import org.springframework.cloud.openfeign.FeignClient;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;

/** Documented internal endpoint (Table 29, p44): 200 recognised, 404 not found. Body is undefined and ignored. */
@FeignClient(name = "TREE-TRACKING-SERVICE", contextId = "treeTracking", url = "${olivesmart.clients.tree-tracking.url:}")
public interface TreeTrackingFeignApi {

    @GetMapping("/internal/trees/{treeId}/history")
    feign.Response history(@PathVariable("treeId") UUID treeId);
}
