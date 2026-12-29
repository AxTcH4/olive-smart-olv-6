import type { z } from "zod";
import { GATEWAY_URL } from "@/lib/config";
import type { ApiResponse } from "@/types/api/api-response";
import { ApiRequestError } from "./errors";

type Method = "GET" | "POST" | "PATCH" | "PUT";

/**
 * The OAuth 2.0 / JWT issuance flow is not specified (Sprint 2, §6.3), so no
 * token is produced by this application. Plug the future flow in here.
 */
let accessTokenProvider: () => string | null = () => null;

export function setAccessTokenProvider(provider: () => string | null) {
  accessTokenProvider = provider;
}

/** Current access token, for the streaming calls of `lib/api/live.ts`. */
export function currentAccessToken(): string | null {
  return accessTokenProvider();
}

/**
 * Single entry point for every Gateway call. Responses use the shared
 * `ApiResponse<T>` envelope of the `api-contract` module; `data` is validated
 * so that an unexpected shape fails loudly instead of being guessed.
 */
export async function request<T>(
  method: Method,
  path: string,
  schema: z.ZodType<T>,
  body?: unknown,
): Promise<T> {
  if (!path.startsWith("/api/")) {
    // Guards against `/internal/**` and direct service URLs.
    throw new Error(`Chemin non public refusé : ${path}`);
  }

  const headers: Record<string, string> = { Accept: "application/json" };
  const isForm = typeof FormData !== "undefined" && body instanceof FormData;
  if (body !== undefined && !isForm) headers["Content-Type"] = "application/json";
  // Login and registration are public: a stale token must never be sent with them (the Gateway answers 401).
  const token = path.startsWith("/api/auth/") ? null : accessTokenProvider();
  if (token) headers.Authorization = `Bearer ${token}`;

  let response: Response;
  try {
    response = await fetch(`${GATEWAY_URL}${path}`, {
      method,
      headers,
      // multipart bodies keep the browser-generated Content-Type (with its boundary)
      body: body === undefined ? undefined : isForm ? (body as FormData) : JSON.stringify(body),
    });
  } catch {
    throw new ApiRequestError(0, "NETWORK_ERROR", "");
  }

  let envelope: Partial<ApiResponse<unknown>> | null = null;
  try {
    envelope = await response.json();
  } catch {
    // Non-JSON body, handled below.
  }

  // Field Inspection answers with the bare payload (no ApiResponse envelope): accept it when the call succeeded.
  if (response.ok && envelope !== null && (Array.isArray(envelope) || !("success" in (envelope as object)))) {
    envelope = { success: true, data: envelope } as Partial<ApiResponse<unknown>>;
  }

  if (!response.ok || envelope?.success === false) {
    throw new ApiRequestError(
      response.status,
      envelope?.error?.code ?? "HTTP_ERROR",
      envelope?.error?.message ?? envelope?.message ?? "",
    );
  }

  const parsed = envelope?.success === true ? schema.safeParse(envelope.data) : null;
  if (!parsed?.success) {
    throw new ApiRequestError(
      response.status,
      "UNEXPECTED_RESPONSE",
      "La réponse ne correspond pas au contrat attendu.",
    );
  }
  return parsed.data;
}
