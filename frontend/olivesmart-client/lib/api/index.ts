import { API_MODE } from "@/lib/config";
import { mockApi } from "@/lib/mock/adapter";
import type { OliveSmartApi } from "./contract";
import { gatewayApi } from "./gateway";

export const isMockMode = API_MODE === "mock";

export const api: OliveSmartApi = isMockMode ? mockApi : gatewayApi;
