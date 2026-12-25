export class ApiRequestError extends Error {
  constructor(
    readonly status: number,
    readonly code: string,
    message: string,
  ) {
    super(message);
    this.name = "ApiRequestError";
  }
}

/** The operation has no documented contract: no request is ever sent. */
export class ContractUndefinedError extends Error {
  constructor(readonly operation: string) {
    super(`Contrat d’intégration non défini : ${operation}.`);
    this.name = "ContractUndefinedError";
  }
}

const STATUS_MESSAGES: Record<number, string> = {
  0: "Impossible de joindre l’API Gateway.",
  400: "Requête invalide. Vérifiez les informations saisies.",
  401: "Authentification requise.",
  403: "Accès interdit.",
  404: "Ressource introuvable.",
  409: "Conflit avec l’état actuel des données.",
  413: "Pièce jointe trop volumineuse.",
  415: "Format de pièce jointe non pris en charge.",
  422: "Données incomplètes ou incohérentes.",
};

export function errorMessage(error: unknown): string {
  if (error instanceof ApiRequestError) {
    const base =
      STATUS_MESSAGES[error.status] ??
      (error.status >= 500 ? "Erreur du serveur." : "La requête a échoué.");
    return error.message && error.message !== base ? `${base} ${error.message}` : base;
  }
  return error instanceof Error ? error.message : "Une erreur inattendue est survenue.";
}
