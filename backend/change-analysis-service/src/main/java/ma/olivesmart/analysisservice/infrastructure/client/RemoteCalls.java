package ma.olivesmart.analysisservice.infrastructure.client;

import feign.FeignException;
import ma.olivesmart.analysisservice.domain.exception.AnalysisFailureException;
import org.springframework.stereotype.Component;
import tools.jackson.databind.JsonNode;
import tools.jackson.databind.ObjectMapper;

import java.util.function.Supplier;

/**
 * Appel d'un service ou d'un worker pendant l'analyse : une erreur devient un AnalysisFailureException
 * dont le code est celui renvoyé par le service appelé (par exemple INCOMPATIBLE_RESOLUTION),
 * ou {dependency}_UNAVAILABLE si le service ne répond pas.
 */
@Component
public class RemoteCalls {

    private final ObjectMapper objectMapper;

    public RemoteCalls(ObjectMapper objectMapper) {
        this.objectMapper = objectMapper;
    }

    public <T> T data(String dependency, Supplier<RemoteApiResponse<T>> call) {
        RemoteApiResponse<T> response;
        try {
            response = call.get();
        } catch (FeignException e) {
            throw fromFeign(dependency, e);
        } catch (RuntimeException e) {
            throw new AnalysisFailureException(dependency + "_UNAVAILABLE", dependency + " injoignable : " + e.getMessage());
        }
        if (response == null || !response.success()) {
            String code = response != null && response.error() != null ? response.error().code() : dependency + "_ERROR";
            throw new AnalysisFailureException(code, response != null ? response.message() : dependency + " : réponse vide");
        }
        return response.data();
    }

    private AnalysisFailureException fromFeign(String dependency, FeignException e) {
        if (e.status() <= 0) {
            return new AnalysisFailureException(dependency + "_UNAVAILABLE", dependency + " injoignable.");
        }
        try {
            JsonNode body = objectMapper.readTree(e.contentUTF8());
            String code = body.path("error").path("code").asString(null);
            String message = body.path("message").asString(e.getMessage());
            if (code != null) {
                return new AnalysisFailureException(code, message);
            }
        } catch (RuntimeException ignored) {
            // corps non JSON : on garde le statut HTTP
        }
        return new AnalysisFailureException(dependency + "_HTTP_" + e.status(), dependency + " a répondu HTTP " + e.status());
    }
}
