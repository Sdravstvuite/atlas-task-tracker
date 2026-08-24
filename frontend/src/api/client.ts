const BASE = (import.meta.env.VITE_API_BASE as string) || "http://localhost:8000/api";

const TOKEN_KEY = "atlas_token";

export function getToken(): string | null {
  return localStorage.getItem(TOKEN_KEY);
}
export function setToken(t: string | null) {
  if (t) localStorage.setItem(TOKEN_KEY, t);
  else localStorage.removeItem(TOKEN_KEY);
}

export class ApiError extends Error {
  status: number;
  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

export async function api<T>(
  path: string,
  options: { method?: string; body?: unknown } = {}
): Promise<T> {
  const headers: Record<string, string> = {};
  const token = getToken();
  if (token) headers["Authorization"] = `Bearer ${token}`;
  if (options.body !== undefined) headers["Content-Type"] = "application/json";

  let res: Response;
  try {
    res = await fetch(`${BASE}${path}`, {
      method: options.method || "GET",
      headers,
      body: options.body !== undefined ? JSON.stringify(options.body) : undefined,
    });
  } catch {
    // fetch бросает TypeError при сетевом сбое (backend недоступен, CORS, DNS).
    throw new ApiError(0, `Сервер недоступен (${BASE}). Проверьте, что backend запущен.`);
  }

  if (res.status === 204) return undefined as T;
  const text = await res.text();
  const data = text ? JSON.parse(text) : undefined;
  if (!res.ok) {
    const detail =
      (data && (data.detail?.[0]?.msg || data.detail)) || res.statusText;
    throw new ApiError(res.status, typeof detail === "string" ? detail : "Ошибка запроса");
  }
  return data as T;
}
