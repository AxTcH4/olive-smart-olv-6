package ma.olivesmart.decline_risk_service.integrations.stub;

import ma.olivesmart.decline_risk_service.integrations.RemoteApiResponse;
import ma.olivesmart.decline_risk_service.integrations.TreeDTO;
import ma.olivesmart.decline_risk_service.integrations.TreeTrackingClient;
import org.springframework.context.annotation.Primary;
import org.springframework.context.annotation.Profile;
import org.springframework.stereotype.Component;

import java.util.UUID;

/**
 * Remplace tree-tracking-service tant qu'il n'est pas disponible (profil « stub », développement uniquement) :
 * tout arbre est connu, sans position.
 */
@Component
@Primary
@Profile("stub")
public class StubTreeTrackingClient implements TreeTrackingClient {

    @Override
    public RemoteApiResponse<TreeDTO> getTree(UUID treeId) {
        return new RemoteApiResponse<>(true, "stub", new TreeDTO(treeId, null, null, null, "TRACKED"));
    }
}
