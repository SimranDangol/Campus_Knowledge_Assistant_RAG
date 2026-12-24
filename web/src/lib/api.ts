/**
 * api.ts - Typed client for the Campus Knowledge Assistant backend.
 *
 * The backend base URL comes from NEXT_PUBLIC_API_URL so the same build can
 * point at localhost in dev and the Render deployment in production.
 */

export const API_URL =
  process.env.NEXT_PUBLIC_API_URL ?? "http://127.0.0.1:8080";

export interface Citation {
  document: string;
  page: number;
}

export interface AskResponse {
  found: boolean;
  answer: string;
  citations: Citation[];
  role: string;
  chunks_retrieved: number;
  pipeline: string;
}

export interface Session {
  username: string;
  role: string | null;
  token: string | null;
}

export interface AdminUser {
  username: string;
  role: string;
  disabled: boolean;
  created_at: string | null;
}

export class ApiError extends Error {
  status: number;
  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

async function request<T>(
  path: string,
  options: RequestInit = {},
  token?: string | null,
): Promise<T> {
  const res = await fetch(`${API_URL}${path}`, {
    ...options,
    headers: {
      "Content-Type": "application/json",
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
      ...(options.headers ?? {}),
    },
  });
  if (!res.ok) {
    let detail = `Request failed (${res.status})`;
    try {
      const body = await res.json();
      if (body?.detail) detail = body.detail;
    } catch {
      /* non-JSON error body */
    }
    throw new ApiError(res.status, detail);
  }
  return res.json() as Promise<T>;
}

export async function login(username: string, password: string): Promise<string> {
  const body = new URLSearchParams({ username, password });
  const res = await fetch(`${API_URL}/token`, {
    method: "POST",
    headers: { "Content-Type": "application/x-www-form-urlencoded" },
    body: body.toString(),
  });
  if (!res.ok) {
    if (res.status === 429) throw new ApiError(429, "Too many attempts. Wait a minute.");
    throw new ApiError(res.status, "Invalid username or password.");
  }
  const data = await res.json();
  return data.access_token as string;
}

export async function fetchMe(token: string): Promise<{ username: string; role: string }> {
  return request("/me", {}, token);
}

export async function ask(
  token: string,
  question: string,
  useGraph: boolean,
): Promise<AskResponse> {
  return request(
    "/ask",
    { method: "POST", body: JSON.stringify({ question, use_graph: useGraph }) },
    token,
  );
}

export async function listUsers(token: string): Promise<AdminUser[]> {
  const data = await request<{ users: AdminUser[] }>("/admin/users", {}, token);
  return data.users;
}

export async function createUser(
  token: string,
  username: string,
  password: string,
  role: string,
): Promise<void> {
  await request(
    "/admin/users",
    { method: "POST", body: JSON.stringify({ username, password, role }) },
    token,
  );
}

export async function updateUser(
  token: string,
  username: string,
  updates: { role?: string; disabled?: boolean; password?: string },
): Promise<void> {
  await request(
    `/admin/users/${encodeURIComponent(username)}`,
    { method: "PATCH", body: JSON.stringify(updates) },
    token,
  );
}
