export type UserRole = "user" | "admin" | "developer";
export type DstAmbiguityPolicy = "raise" | "earlier" | "later";

export interface UserResponse {
  id: string;
  email: string;
  role: UserRole;
  is_active: boolean;
  created_at: string;
}

export interface AuthRegisterRequest {
  email: string;
  password: string;
}

export interface AuthLoginRequest {
  email: string;
  password: string;
}

export interface RefreshTokenRequest {
  refresh_token?: string | null;
}

export interface LogoutRequest {
  refresh_token?: string | null;
}

export interface AuthTokenResponse {
  access_token: string;
  refresh_token?: string | null;
  token_type: "bearer";
  expires_in: number;
  user: UserResponse;
}

export interface ProfileCreateRequest {
  name: string;
  birth_date: string;
  birth_time: string;
  latitude: number;
  longitude: number;
  iana_timezone?: string | null;
  dst_ambiguity_policy: DstAmbiguityPolicy;
  place_name?: string | null;
  user_id?: string | null;
}

export interface ProfileResponse {
  id: string;
  user_id: string | null;
  name: string;
  birth_date: string;
  birth_time: string;
  latitude: number;
  longitude: number;
  iana_timezone: string;
  dst_ambiguity_policy: string;
  place_name: string | null;
  created_at: string;
}

export interface PaginatedProfilesResponse {
  items: ProfileResponse[];
  total: number;
  limit: number;
  offset: number;
}

export interface HealthDependencyPayload {
  status: "up" | "down";
  detail?: string | null;
}

export interface HealthLiveResponse {
  status: "ok";
  service: string;
  engine_version: string;
  min_mobile_version: string;
}

export interface HealthReadyResponse {
  status: "ready" | "degraded";
  engine_version: string;
  min_mobile_version: string;
  dependencies: Record<string, HealthDependencyPayload>;
}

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
