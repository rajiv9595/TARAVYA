import type { components } from "@/types/api.generated";

export type UserResponse = Omit<components["schemas"]["UserResponse"], "role"> & {
  role: "user" | "admin" | "developer";
};
export type AuthRegisterRequest = components["schemas"]["AuthRegisterRequest"];
export type AuthLoginRequest = components["schemas"]["AuthLoginRequest"];
export type AuthTokenResponse = components["schemas"]["AuthTokenResponse"];
export type DstAmbiguityPolicy = components["schemas"]["DstAmbiguityPolicy"];
export type ProfileCreateRequest = components["schemas"]["ProfileCreateRequest"];
export type ProfileResponse = components["schemas"]["ProfileResponse"];
export type PaginatedProfilesResponse = components["schemas"]["PaginatedProfilesResponse"];

export interface ValidationIssueItem {
  loc?: (string | number)[];
  msg?: string;
  type?: string;
  ctx?: Record<string, unknown>;
}

export interface ErrorDetailPayload {
  code: string;
  message: string;
  details?: {
    errors?: ValidationIssueItem[];
    [key: string]: unknown;
  };
  correlation_id?: string | null;
}

export interface ErrorEnvelopePayload {
  error: ErrorDetailPayload;
}

export interface ClientSessionResponse {
  authenticated: boolean;
  access_token: string | null;
  expires_in: number | null;
  user: UserResponse | null;
}
