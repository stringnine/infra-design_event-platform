import { useState, type FormEvent } from 'react';
import { ArrowLeft, ArrowUpRight, Eye, EyeOff, Link2 } from 'lucide-react';
import { Link, Navigate, useNavigate, useSearchParams } from 'react-router-dom';
import { ApiError, errorMessage, post } from '../api/client';
import { useAuth } from '../auth/useAuth';
import { safeRedirect } from '../lib/format';
import { Loading, Notice } from '../components/UI';

export function AuthPage() {
  const auth = useAuth();
  const navigate = useNavigate();
  const [params, setParams] = useSearchParams();
  const signup = params.get('mode') === 'signup';
  const redirect = safeRedirect(params.get('redirect'));
  const [visible, setVisible] = useState(false);
  const [pending, setPending] = useState(false);
  const [error, setError] = useState<string>();
  const [info, setInfo] = useState<string>();
  const setMode = (next: boolean) => {
    const updated = new URLSearchParams(params);
    if (next) updated.set('mode', 'signup');
    else updated.delete('mode');
    setParams(updated, { replace: true });
    setError(undefined);
    setInfo(undefined);
  };
  const submit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    const loginId = String(form.get('loginId') ?? '').trim();
    const password = String(form.get('password') ?? '');
    const nickname = String(form.get('nickname') ?? '').trim();
    if (signup && (!nickname || new TextEncoder().encode(password).length > 72)) {
      setError(
        !nickname
          ? '닉네임을 입력해 주세요.'
          : '비밀번호는 UTF-8 기준 72바이트 이하로 입력해 주세요.',
      );
      return;
    }
    setPending(true);
    setError(undefined);
    setInfo(undefined);
    let created = false;
    try {
      if (signup) {
        await post('/auth/signup', { loginId, password, nickname });
        created = true;
      }
      await auth.login(loginId, password);
      navigate(redirect, { replace: true });
    } catch (cause) {
      if (created) {
        const updated = new URLSearchParams(params);
        updated.delete('mode');
        setParams(updated, { replace: true });
        setInfo('회원가입이 완료되었어요. 가입한 아이디로 로그인해 주세요.');
      }
      setError(
        cause instanceof ApiError && cause.fields.length
          ? cause.fields.map((field) => field.reason).join(' ')
          : errorMessage(cause),
      );
    } finally {
      setPending(false);
    }
  };
  if (auth.user) return <Navigate to={redirect} replace />;
  if (auth.status === 'loading')
    return (
      <div className="container page-space">
        <Loading label="로그인 정보를 확인하고 있어요" />
      </div>
    );
  return (
    <div className="container auth-page">
      <aside className="auth-story">
        <span className="eyebrow">YOUR NEXT CHAPTER</span>
        <h1>
          새로운 연결,
          <br />
          여기서 시작<span>.</span>
        </h1>
        <p>
          함께 배우고, 도전하고, 성장하는
          <br />
          대학생들의 다음 만남.
        </p>
        <div className="auth-art" aria-hidden="true">
          <div className="auth-orbit" />
          <div className="auth-link">
            <Link2 size={96} strokeWidth={1.2} />
          </div>
          <span className="auth-art-label">
            DIFFERENT CAMPUSES.
            <br />
            <strong>ONE CONNECTION.</strong>
          </span>
          <span className="auth-star">✳</span>
        </div>
        <span className="auth-story-footer">CAMPUS LINK · OPEN TO ALL CAMPUSES</span>
      </aside>
      <section className="auth-form-panel">
        <Link className="back-link" to="/">
          <ArrowLeft size={16} />
          행사 둘러보기
        </Link>
        <div className="auth-form-intro">
          <span className="section-kicker">WELCOME TO CAMPUS LINK</span>
          <h2>{signup ? '함께할 준비가 되었나요?' : '다시 만나서 반가워요'}</h2>
          <p>
            {signup
              ? '간단한 가입으로 새로운 만남을 시작해요.'
              : '로그인하고 나의 다음 행사를 만나보세요.'}
          </p>
        </div>
        <nav className="auth-tabs" aria-label="인증 방식">
          <button
            className={!signup ? 'active' : ''}
            disabled={pending}
            onClick={() => setMode(false)}
            aria-current={!signup ? 'page' : undefined}
          >
            로그인
          </button>
          <button
            className={signup ? 'active' : ''}
            disabled={pending}
            onClick={() => setMode(true)}
            aria-current={signup ? 'page' : undefined}
          >
            회원가입
          </button>
        </nav>
        {info && <Notice tone="info">{info}</Notice>}
        {error && <Notice>{error}</Notice>}
        <form className="form-stack" onSubmit={(event) => void submit(event)}>
          <label className="field">
            아이디
            <input
              name="loginId"
              autoComplete="username"
              placeholder="아이디를 입력해 주세요"
              required
              minLength={3}
              maxLength={32}
              pattern="[A-Za-z0-9][A-Za-z0-9_]{2,31}"
              disabled={pending}
            />
            {signup && <small>영문·숫자로 시작하는 3–32자, 밑줄 사용 가능</small>}
          </label>
          {signup && (
            <label className="field">
              닉네임
              <input
                name="nickname"
                autoComplete="nickname"
                placeholder="어떤 이름으로 불러드릴까요?"
                required
                maxLength={30}
                disabled={pending}
              />
            </label>
          )}
          <label className="field">
            비밀번호
            <span className="password-input">
              <input
                name="password"
                autoComplete={signup ? 'new-password' : 'current-password'}
                type={visible ? 'text' : 'password'}
                placeholder={signup ? '8자 이상 입력해 주세요' : '비밀번호를 입력해 주세요'}
                required
                minLength={signup ? 8 : undefined}
                maxLength={64}
                disabled={pending}
              />
              <button
                type="button"
                className="icon-button"
                aria-label={visible ? '비밀번호 숨기기' : '비밀번호 표시'}
                onClick={() => setVisible((value) => !value)}
              >
                {visible ? <EyeOff size={19} /> : <Eye size={19} />}
              </button>
            </span>
          </label>
          <button className="button button--primary button--full" disabled={pending} type="submit">
            {pending ? (
              <>
                <span className="spinner" />
                잠시만 기다려 주세요
              </>
            ) : (
              <>
                {signup ? '가입하고 시작하기' : '로그인'}
                <ArrowUpRight size={18} />
              </>
            )}
          </button>
        </form>
        <div className="auth-footnote">
          <span />
          행사 둘러보기는 로그인 없이도 가능해요.
        </div>
      </section>
    </div>
  );
}
