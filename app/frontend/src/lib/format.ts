import type { Category, RegistrationStatus } from '../api/types';

export const categoryLabels: Record<Category, string> = {
  SEMINAR: '세미나',
  LECTURE: '강연',
  HACKATHON: '해커톤',
  FESTIVAL: '축제',
  OTHER: '기타 행사',
};
export const statusLabels: Record<RegistrationStatus, string> = {
  UPCOMING: '신청 예정',
  OPEN: '신청 가능',
  FULL: '정원 마감',
  CLOSED: '신청 마감',
};
export function date(value: string) {
  return new Intl.DateTimeFormat('ko-KR', {
    timeZone: 'Asia/Seoul',
    month: 'long',
    day: 'numeric',
    weekday: 'short',
  }).format(new Date(value));
}
export function time(value: string) {
  return new Intl.DateTimeFormat('ko-KR', {
    timeZone: 'Asia/Seoul',
    hour: '2-digit',
    minute: '2-digit',
    hour12: false,
  }).format(new Date(value));
}
export function dateTime(value: string) {
  return `${date(value)} ${time(value)}`;
}
export function fullDate(value: string) {
  return new Intl.DateTimeFormat('ko-KR', {
    timeZone: 'Asia/Seoul',
    year: 'numeric',
    month: '2-digit',
    day: '2-digit',
  }).format(new Date(value));
}
export function eventTime(start: string, end: string) {
  return `${dateTime(start)} – ${fullDate(start) === fullDate(end) ? time(end) : dateTime(end)}`;
}
export function safeRedirect(value: string | null) {
  if (!value || !value.startsWith('/') || value.startsWith('//') || value.includes('\\'))
    return '/';
  try {
    const parsed = new URL(value, window.location.origin);
    if (parsed.origin !== window.location.origin || parsed.pathname === '/auth') return '/';
    return `${parsed.pathname}${parsed.search}${parsed.hash}`;
  } catch {
    return '/';
  }
}
export function loginPath(redirect: string) {
  return `/auth?redirect=${encodeURIComponent(redirect)}`;
}
export function seoulInputToInstant(value: string) {
  return new Date(`${value}:00+09:00`).toISOString();
}
