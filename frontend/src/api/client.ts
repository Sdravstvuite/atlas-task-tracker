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
  const headers: Record<string, string> = { Accept: "application/json" };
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
  let text: string;
  try {
    text = await res.text();
  } catch {
    throw new ApiError(0, "Не удалось получить ответ сервера. Проверьте соединение с backend.");
  }

  let data: unknown;
  if (text.trim()) {
    try {
      data = JSON.parse(text);
    } catch {
      const isHtml = (res.headers.get("content-type") || "").includes("text/html") ||
        /^\s*</.test(text);
      const message = isHtml
        ? `API вернул HTML вместо JSON (HTTP ${res.status}). Проверьте маршрутизацию /api в Nginx и доступность backend.`
        : `API вернул некорректный ответ (HTTP ${res.status}). Проверьте backend и прокси.`;
      throw new ApiError(res.ok ? 502 : res.status, message);
    }
  }
  if (!res.ok) {
    const errorData = data && typeof data === "object" ? data as { detail?: unknown } : undefined;
    const detail = errorData?.detail;
    const message = Array.isArray(detail) ? detail[0]?.msg : detail;
    throw new ApiError(res.status, typeof message === "string" ? message : res.statusText || "Ошибка запроса");
  }
  return data as T;
}
