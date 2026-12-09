import { useEffect, useState } from 'react';
import { ArrowUpRight, LogOut, Ticket } from 'lucide-react';
import { Link, NavLink, Outlet, useLocation, useNavigate } from 'react-router-dom';
import { useAuth } from '../auth/useAuth';
import { errorMessage } from '../api/client';
import { Notice } from './UI';

export function Layout() {
  const auth = useAuth();
  const location = useLocation();
  const navigate = useNavigate();
  const [loggingOut, setLoggingOut] = useState(false);
  const [logoutError, setLogoutError] = useState<string>();
  useEffect(() => {
    window.scrollTo({ top: 0, behavior: 'instant' });
  }, [location.pathname]);
  const logout = async () => {
    setLoggingOut(true);
    setLogoutError(undefined);
    try {
      await auth.logout();
      if (/^\/(admin|my)(\/|$)/.test(location.pathname)) navigate('/');
    } catch (error) {
      setLogoutError(errorMessage(error));
    } finally {
      setLoggingOut(false);
    }
  };
  return (
    <>
      <a className="skip-link" href="#main">
        본문 바로가기
      </a>
      <div className="announcement">
        <span className="announcement-dot" />
        대학의 경계를 넘는 만남, 캠퍼스링크
        <span className="announcement-tag">OPEN TO ALL CAMPUSES</span>
      </div>
      <header className="site-header">
        <div className="container header-inner">
          <Link className="wordmark" to="/" aria-label="캠퍼스링크 홈">
            <img src="/favicon.svg" alt="" width="33" height="33" />
            <span>
              캠퍼스링크<small>CAMPUS LINK</small>
            </span>
          </Link>
          <nav className="header-nav" aria-label="주 메뉴">
            <NavLink to="/" end>
              행사 둘러보기
            </NavLink>
            <NavLink to="/my/registrations">
              내 신청
              <Ticket size={15} aria-hidden="true" />
            </NavLink>
            {auth.user?.role === 'ADMIN' && <NavLink to="/admin">행사 관리</NavLink>}
          </nav>
          <div className="header-auth">
            {auth.user ? (
              <>
                <span className="user-name">
                  <span className="avatar">{auth.user.nickname.slice(0, 1)}</span>
                  <span>
                    {auth.user.nickname}
                    <small>님</small>
                  </span>
                </span>
                <button
                  className="icon-button logout-button"
                  aria-label="로그아웃"
                  disabled={loggingOut}
                  onClick={() => void logout()}
                >
                  <LogOut size={18} />
                </button>
              </>
            ) : (
              <Link className="header-login" to="/auth">
                로그인<span className="login-divider">/</span>회원가입
                <ArrowUpRight size={16} />
              </Link>
            )}
          </div>
        </div>
      </header>
      {logoutError && (
        <div className="container top-notice">
          <Notice>{logoutError}</Notice>
        </div>
      )}
      <main id="main">
        <Outlet />
      </main>
      <footer className="site-footer">
        <div className="container footer-inner">
          <div>
            <Link to="/" className="footer-brand">
              캠퍼스링크<span>↗</span>
            </Link>
            <p>
              대학의 경계를 넘어,
              <br />
              새로운 배움과 만남을 연결합니다.
            </p>
          </div>
          <div className="footer-right">
            <nav aria-label="하단 메뉴">
              <Link to="/">행사 둘러보기</Link>
              <Link to="/my/registrations">내 신청</Link>
            </nav>
            <p>© {new Date().getFullYear()} Campus Link. All rights reserved.</p>
          </div>
        </div>
      </footer>
    </>
  );
}
