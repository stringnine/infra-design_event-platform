import type { ApiEnvelope, FieldError } from './types';

export const SESSION_EXPIRED = 'campus-link:session-expired';

export class ApiError extends Error {
  readonly status: number;
  readonly code: string;
  readonly fields: FieldError[];
  constructor(status: number, code: string, message: string, fields: FieldError[] = []) {
    super(message);
    this.name = 'ApiError';
    this.status = status;
    this.code = code;
    this.fields = fields;
  }
}

const messages: Record<string, string> = {
  LOGIN_FAILED: '아이디 또는 비밀번호를 확인해 주세요.',
  UNAUTHENTICATED: '로그인이 필요해요. 다시 로그인해 주세요.',
  FORBIDDEN: '이 기능을 사용할 권한이 없어요.',
  LOGIN_ID_DUPLICATED: '이미 사용 중인 아이디예요. 다른 아이디를 입력해 주세요.',
  ALREADY_REGISTERED: '이미 신청한 행사예요. 내 신청에서 확인할 수 있어요.',
  EVENT_FULL: '아쉽지만 정원이 모두 찼어요.',
  REGISTRATION_NOT_OPEN: '아직 신청이 시작되지 않았어요.',
  REGISTRATION_CLOSED: '행사 신청이 마감되었어요.',
  INVALID_CSRF_TOKEN: '인증 정보를 새로 확인해야 해요. 다시 시도해 주세요.',
  TEMPORARILY_UNAVAILABLE: '잠시 요청이 몰리고 있어요. 조금 후에 다시 시도해 주세요.',
  INTERNAL_ERROR: '요청을 처리하지 못했어요. 잠시 후 다시 시도해 주세요.',
  RESOURCE_NOT_FOUND: '요청한 정보를 찾을 수 없어요.',
  INVALID_EVENT_DATES: '행사 일시와 신청 기간의 순서를 확인해 주세요.',
};

interface RequestOptions {
  method?: 'GET' | 'POST';
  body?: unknown;
  signal?: AbortSignal;
  csrf?: { headerName: string; token: string };
}

async function send<T>(path: string, options: RequestOptions = {}): Promise<T> {
  const headers: Record<string, string> = { Accept: 'application/json' };
  if (options.body !== undefined) headers['Content-Type'] = 'application/json';
  if (options.csrf) headers[options.csrf.headerName] = options.csrf.token;
  let response: Response;
  try {
    response = await fetch(`/api${path}`, {
      method: options.method ?? 'GET',
      credentials: 'include',
      headers,
      body: options.body === undefined ? undefined : JSON.stringify(options.body),
      cache: 'no-store',
      signal: options.signal
        ? AbortSignal.any([options.signal, AbortSignal.timeout(12000)])
        : AbortSignal.timeout(12000),
    });
  } catch (error) {
    if (options.signal?.aborted) throw error;
    throw new ApiError(
      0,
      'NETWORK_ERROR',
      '서버에 연결하지 못했어요. 연결 상태를 확인하고 다시 시도해 주세요.',
    );
  }
  if (response.status === 204) return undefined as T;
  let payload: ApiEnvelope<T>;
  try {
    payload = (await response.json()) as ApiEnvelope<T>;
  } catch {
    throw new ApiError(
      response.status,
      'INVALID_RESPONSE',
      '서버 응답을 확인하지 못했어요. 잠시 후 다시 시도해 주세요.',
    );
  }
  if (!response.ok || !payload.success) {
    if (response.status === 401 && !['/auth/login', '/auth/me'].includes(path)) {
      window.dispatchEvent(new Event(SESSION_EXPIRED));
    }
    throw new ApiError(
      response.status,
      payload.code,
      messages[payload.code] ?? payload.message ?? '요청을 처리하지 못했어요.',
      payload.errors ?? [],
    );
  }
  return payload.data;
}

interface Csrf {
  headerName: string;
  token: string;
}
let csrfRequest: Promise<Csrf> | undefined;
export function resetCsrf() {
  csrfRequest = undefined;
}
function csrf(force = false): Promise<Csrf> {
  if (force) resetCsrf();
  csrfRequest ??= send<Csrf>('/auth/csrf').catch((error: unknown) => {
    resetCsrf();
    throw error;
  });
  return csrfRequest;
}
export function get<T>(path: string, signal?: AbortSignal) {
  return send<T>(path, { signal });
}
export async function post<T>(path: string, body?: unknown): Promise<T> {
  const token = await csrf();
  try {
    return await send<T>(path, { method: 'POST', body, csrf: token });
  } catch (error) {
    // Only an explicit CSRF rejection is safe to retry. Never retry an uncertain registration.
    if (error instanceof ApiError && error.code === 'INVALID_CSRF_TOKEN') {
      return send<T>(path, { method: 'POST', body, csrf: await csrf(true) });
    }
    throw error;
  }
}
export function errorMessage(error: unknown) {
  return error instanceof Error ? error.message : '요청을 처리하지 못했어요. 다시 시도해 주세요.';
}
