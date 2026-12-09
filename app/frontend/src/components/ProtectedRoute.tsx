import type { ReactNode } from 'react';
import { Link, useLocation } from 'react-router-dom';
import { ArrowRight } from 'lucide-react';
import { useAuth } from '../auth/useAuth';
import { loginPath } from '../lib/format';
import { EmptyState, ErrorState, Loading } from './UI';

export function ProtectedRoute({
  children,
  admin = false,
}: {
  children: ReactNode;
  admin?: boolean;
}) {
  const auth = useAuth();
  const location = useLocation();
  if (auth.status === 'loading')
    return (
      <div className="container page-space">
        <Loading label="로그인 정보를 확인하고 있어요" />
      </div>
    );
  if (auth.status === 'error')
    return (
      <div className="container page-space">
        <ErrorState
          error={new Error('로그인 정보를 확인하지 못했어요. 연결 상태를 확인해 주세요.')}
          onRetry={auth.reload}
        />
      </div>
    );
  if (!auth.user)
    return (
      <div className="container page-space">
        <EmptyState
          title="로그인하고 내 행사를 만나보세요"
          description="신청 내역은 로그인 후 확인할 수 있어요."
          action={
            <Link
              className="button button--primary"
              to={loginPath(location.pathname + location.search)}
            >
              로그인하기
              <ArrowRight size={17} />
            </Link>
          }
        />
      </div>
    );
  if (admin && auth.user.role !== 'ADMIN')
    return (
      <div className="container page-space">
        <EmptyState
          title="관리자만 이용할 수 있는 페이지예요"
          description="참여하고 싶은 행사는 누구나 둘러볼 수 있어요."
          action={
            <Link className="button button--primary" to="/">
              행사 둘러보기
            </Link>
          }
        />
      </div>
    );
  return children;
}
