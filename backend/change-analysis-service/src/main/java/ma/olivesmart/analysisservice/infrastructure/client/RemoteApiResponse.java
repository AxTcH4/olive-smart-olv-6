package ma.olivesmart.analysisservice.infrastructure.client;

/**
 * Lecture de l'enveloppe ApiResponse renvoyée par un autre service ou un worker.
 * La classe ApiResponse d'api-contract n'a pas de constructeur utilisable par Jackson.
 */
public record RemoteApiResponse<T>(boolean success, String message, T data, RemoteApiError error) {

    public record RemoteApiError(String code, Object details) {
    }
}
