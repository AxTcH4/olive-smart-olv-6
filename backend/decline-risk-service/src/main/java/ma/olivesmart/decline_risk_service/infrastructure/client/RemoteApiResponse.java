package ma.olivesmart.decline_risk_service.infrastructure.client;

/**
 * Lecture de l'enveloppe ApiResponse renvoyée par un autre service.
 * La classe ApiResponse d'api-contract n'a pas de constructeur utilisable par Jackson.
 */
public record RemoteApiResponse<T>(boolean success, String message, T data) {
}
