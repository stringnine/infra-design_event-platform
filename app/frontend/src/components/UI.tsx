import { AlertCircle, ArrowLeft, ArrowRight, CalendarDays, RefreshCw } from 'lucide-react';
import { Link } from 'react-router-dom';
import type { ReactNode } from 'react';
import { errorMessage } from '../api/client';

export function Notice({
  children,
  tone = 'error',
}: {
  children: ReactNode;
  tone?: 'error' | 'info';
}) {
  return (
    <div className={`notice notice--${tone}`} role={tone === 'error' ? 'alert' : 'status'}>
      <AlertCircle size={18} aria-hidden="true" />
      <div>{children}</div>
    </div>
  );
}
export function Loading({ label = '불러오는 중이에요' }: { label?: string }) {
  return (
    <div className="loading-state" role="status">
      <span className="spinner" />
      <span>{label}</span>
    </div>
  );
}
export function ErrorState({ error, onRetry }: { error: unknown; onRetry: () => void }) {
  return (
    <div className="state-panel">
      <span className="state-icon">
        <AlertCircle />
      </span>
      <h2>잠시 연결이 원활하지 않아요</h2>
      <p>{errorMessage(error)}</p>
      <button className="button button--secondary" onClick={onRetry}>
        <RefreshCw size={16} />
        다시 시도
      </button>
    </div>
  );
}
export function EmptyState({
  title,
  description,
  action,
}: {
  title: string;
  description: string;
  action?: ReactNode;
}) {
  return (
    <div className="state-panel">
      <span className="state-icon">
        <CalendarDays />
      </span>
      <h2>{title}</h2>
      <p>{description}</p>
      {action}
    </div>
  );
}
export function NotFound({ title = '페이지를 찾을 수 없어요' }: { title?: string }) {
  return (
    <div className="container page-space">
      <EmptyState
        title={title}
        description="주소를 확인하거나 새로운 행사를 둘러보세요."
        action={
          <Link className="button button--primary" to="/">
            행사 둘러보기
            <ArrowRight size={17} />
          </Link>
        }
      />
    </div>
  );
}
export function Pagination({
  page,
  pages,
  onChange,
}: {
  page: number;
  pages: number;
  onChange: (page: number) => void;
}) {
  if (pages <= 1) return null;
  return (
    <nav className="pagination" aria-label="목록 페이지">
      <button
        className="icon-button"
        aria-label="이전 페이지"
        disabled={page === 0}
        onClick={() => onChange(page - 1)}
      >
        <ArrowLeft size={18} />
      </button>
      <span>
        <strong>{page + 1}</strong> / {pages}
      </span>
      <button
        className="icon-button"
        aria-label="다음 페이지"
        disabled={page + 1 >= pages}
        onClick={() => onChange(page + 1)}
      >
        <ArrowRight size={18} />
      </button>
    </nav>
  );
}
