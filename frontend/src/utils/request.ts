// Thin fetch wrapper. Every endpoint returns the unified ApiResponse envelope;
// this unwraps `data` and throws on `success === false`.

export interface ApiResponse<T> {
  success: boolean
  message?: string
  data?: T
  error?: { code: string; details?: string } | null
  timestamp?: string
}

export interface RequestOptions {
  method?: 'GET' | 'POST' | 'PUT' | 'PATCH' | 'DELETE'
  params?: Record<string, string | number>
  body?: unknown
  headers?: Record<string, string>
  timeout?: number
}

const BASE_URL = (import.meta.env.VITE_API_BASE_URL as string | undefined) ?? ''

function buildUrl(path: string, params?: Record<string, string | number>): string {
  const url = new URL(path, BASE_URL || location.origin)
  if (params) {
    Object.entries(params).forEach(([k, v]) => url.searchParams.append(k, String(v)))
  }
  return url.toString()
}

export async function request<T>(path: string, options: RequestOptions = {}): Promise<T> {
  const { method = 'GET', params, body, headers = {}, timeout = 30000 } = options
  const controller = new AbortController()
  const id = setTimeout(() => controller.abort(), timeout)

  try {
    const res = await fetch(buildUrl(path, params), {
      method,
      headers: { ...(body ? { 'Content-Type': 'application/json' } : {}), ...headers },
      body: body ? JSON.stringify(body) : undefined,
      signal: controller.signal,
    })

    const text = await res.text()
    let json: ApiResponse<T> | null = null
    try {
      json = text ? (JSON.parse(text) as ApiResponse<T>) : null
    } catch {
      /* non-JSON response */
    }

    if (!res.ok || !json || json.success === false) {
      const message =
        json?.message ?? json?.error?.details ?? res.statusText ?? 'Request failed'
      throw new Error(message)
    }

    return json.data as T
  } finally {
    clearTimeout(id)
  }
}

export const get = <T>(
  path: string,
  params?: Record<string, string | number>,
  opts?: RequestOptions,
) => request<T>(path, { method: 'GET', params, ...opts })

export const post = <T>(path: string, body?: unknown, opts?: RequestOptions) =>
  request<T>(path, { method: 'POST', body, ...opts })
