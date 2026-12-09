import { useState, type FormEvent } from 'react';
import {
  ArrowLeft,
  ArrowRight,
  ArrowUpRight,
  CalendarDays,
  Check,
  CheckCircle2,
  ChevronRight,
  Clock3,
  MapPin,
  RefreshCw,
  School,
  ShieldCheck,
  Ticket,
  Users,
} from 'lucide-react';
import { Link, useParams, useSearchParams } from 'react-router-dom';
import { ApiError, errorMessage, post } from '../api/client';
import type { EventDetail, Page, Registration } from '../api/types';
import { useAuth } from '../auth/useAuth';
import { useAvailability } from '../hooks/useAvailability';
import { useRemote } from '../hooks/useRemote';
import { categoryLabels, dateTime, eventTime, loginPath, statusLabels } from '../lib/format';
import { Dialog } from '../components/Dialog';
import { EventPoster } from '../components/EventPoster';
import { ErrorState, Loading, NotFound, Notice } from '../components/UI';

export function EventDetailPage() {
  const { eventId = '' } = useParams();
  return <EventContent key={eventId} eventId={eventId} />;
}

function EventContent({ eventId }: { eventId: string }) {
  const validId = /^[a-f\d]{8}-(?:[a-f\d]{4}-){3}[a-f\d]{12}$/i.test(eventId);
  const auth = useAuth();
  const [params, setParams] = useSearchParams();
  const details = useRemote<EventDetail>(validId ? `/events/${eventId}` : null);
  const availability = useAvailability(details.data?.id ?? null);
  const mine = useRemote<Page<Registration>>(
    auth.user && validId ? `/registrations/me?eventId=${eventId}` : null,
  );
  const [loginOpen, setLoginOpen] = useState(false);
  const [applyRequested, setApplyRequested] = useState(false);
  const [pending, setPending] = useState(false);
  const [error, setError] = useState<string>();
  const [uncertain, setUncertain] = useState(false);
  const [confirmed, setConfirmed] = useState<Registration>();
  const event = details.data;
  const seats = availability.data;
  const registered = (mine.data?.totalElements ?? 0) > 0 || !!confirmed;
  const applyOpen =
    !!confirmed ||
    (!!auth.user &&
      !!event &&
      seats?.status === 'OPEN' &&
      !registered &&
      !mine.loading &&
      !mine.error &&
      (applyRequested || params.get('apply') === '1'));
  const returnPath = `/events/${eventId}?apply=1`;
  const closeApply = () => {
    setApplyRequested(false);
    setConfirmed(undefined);
    setError(undefined);
    setUncertain(false);
    if (params.has('apply')) {
      const next = new URLSearchParams(params);
      next.delete('apply');
      setParams(next, { replace: true });
    }
  };
  const startApply = () => {
    if (auth.status === 'error') {
      auth.reload();
      return;
    }
    if (!auth.user) {
      setLoginOpen(true);
      return;
    }
    setError(undefined);
    setUncertain(false);
    setApplyRequested(true);
  };
  const submit = async (formEvent: FormEvent<HTMLFormElement>) => {
    formEvent.preventDefault();
    if (!auth.user || !event || pending) return;
    const schoolName = String(new FormData(formEvent.currentTarget).get('schoolName') ?? '').trim();
    if (!schoolName) {
      setError('학교명을 입력해 주세요.');
      return;
    }
    setPending(true);
    setError(undefined);
    try {
      const record = await post<Registration>(`/events/${eventId}/registrations`, { schoolName });
      setConfirmed(record);
      mine.reload();
      availability.reload();
    } catch (cause) {
      if (cause instanceof ApiError && cause.status === 401) {
        closeApply();
        setLoginOpen(true);
      } else {
        setError(errorMessage(cause));
        if (cause instanceof ApiError && (cause.status === 0 || cause.status >= 500))
          setUncertain(true);
        mine.reload();
        availability.reload();
      }
    } finally {
      setPending(false);
    }
  };
  if (!validId) return <NotFound title="행사를 찾을 수 없어요" />;
  if (details.loading)
    return (
      <div className="container page-space">
        <Loading label="행사를 불러오고 있어요" />
      </div>
    );
  if (details.error)
    return details.error instanceof ApiError && details.error.status === 404 ? (
      <NotFound title="행사를 찾을 수 없어요" />
    ) : (
      <div className="container page-space">
        <ErrorState error={details.error} onRetry={details.reload} />
      </div>
    );
  if (!event) return null;
  const actionDisabled =
    auth.status === 'loading' ||
    !seats ||
    !!availability.error ||
    seats.status !== 'OPEN' ||
    (!!auth.user && (mine.loading || !!mine.error));
  const actionLabel =
    auth.status === 'error'
      ? '로그인 상태 다시 확인'
      : !seats
        ? '신청 정보 확인 중'
        : seats.status === 'OPEN'
          ? '참가 신청하기'
          : statusLabels[seats.status];
  return (
    <div className="container detail-page">
      <nav className="breadcrumbs" aria-label="현재 위치">
        <Link to="/">행사 둘러보기</Link>
        <ChevronRight size={14} />
        <span>{categoryLabels[event.category]}</span>
      </nav>
      <div className="detail-layout">
        <article className="detail-content">
          <div className="detail-poster">
            <EventPoster category={event.category} />
          </div>
          <div className="detail-heading">
            <div className="detail-tags">
              <span className="badge badge--category">{categoryLabels[event.category]}</span>
              <span className="text-tag">대학 연합</span>
              <span className="text-tag">무료</span>
            </div>
            <h1>{event.title}</h1>
            <p className="detail-host">
              <span className="host-avatar">{event.organizer.slice(0, 1)}</span>
              {event.organizer}
              <ShieldCheck size={16} aria-hidden="true" />
            </p>
          </div>
          <dl className="event-facts">
            <div>
              <dt>
                <CalendarDays size={19} />
                행사 일시
              </dt>
              <dd>
                {eventTime(event.startsAt, event.endsAt)}
                <small>한국 시간 기준</small>
              </dd>
            </div>
            <div>
              <dt>
                <MapPin size={19} />
                행사 장소
              </dt>
              <dd>{event.venue}</dd>
            </div>
            <div>
              <dt>
                <Users size={19} />
                참가 대상
              </dt>
              <dd>{event.targetAudience}</dd>
            </div>
            <div>
              <dt>
                <Clock3 size={19} />
                신청 기간
              </dt>
              <dd>
                {dateTime(event.registrationOpensAt)}
                <span className="date-separator">–</span>
                {dateTime(event.registrationClosesAt)}
              </dd>
            </div>
          </dl>
          <section className="event-description">
            <h2>행사 소개</h2>
            <div>{event.description}</div>
          </section>
          <section className="event-guide">
            <h2>참가 전 확인해 주세요</h2>
            <ul>
              <li>
                <Check size={17} />
                무료로 참여하는 개인 신청 행사예요.
              </li>
              <li>
                <Check size={17} />한 행사에 한 번만 신청할 수 있어요.
              </li>
              <li>
                <Check size={17} />
                신청 후 내 신청에서 행사 정보를 확인해 주세요.
              </li>
            </ul>
          </section>
          <Link className="back-link" to="/">
            <ArrowLeft size={16} />
            다른 행사 둘러보기
          </Link>
        </article>
        <aside className="reservation-sidebar">
          <div className="reservation-card">
            <div className="reservation-top">
              <span>새로운 경험의 시작</span>
              <Ticket size={21} />
            </div>
            <div className="reservation-price">
              <strong>무료</strong>
              <span>개인 참가 · 1인 1회</span>
            </div>
            <div className="capacity-box">
              <div className="capacity-title">
                <span>
                  <i className={availability.error ? 'live-dot live-dot--muted' : 'live-dot'} />
                  실시간 잔여 정원
                </span>
                {seats && (
                  <span className={`badge badge--${seats.status.toLowerCase()}`}>
                    {statusLabels[seats.status]}
                  </span>
                )}
              </div>
              <div className="capacity-count" aria-live="polite">
                <strong>{seats?.remaining ?? '—'}</strong>
                <span>/ {event.capacity}명</span>
              </div>
              <div className="capacity-track" aria-hidden="true">
                <span
                  style={{
                    width: `${seats ? Math.min(100, (seats.registeredCount / seats.capacity) * 100) : 0}%`,
                  }}
                />
              </div>
              <p>
                {seats
                  ? `${seats.registeredCount}명이 함께할 예정이에요.`
                  : '현재 정원을 확인하고 있어요.'}
              </p>
            </div>
            {Boolean(availability.error) && (
              <div className="capacity-error" role="alert">
                정원 정보를 갱신하지 못했어요.
                <button onClick={availability.reload}>
                  <RefreshCw size={13} />
                  다시 확인
                </button>
              </div>
            )}
            {Boolean(mine.error) && (
              <Notice>
                신청 여부를 확인하지 못했어요.{' '}
                <button className="text-button" onClick={mine.reload}>
                  다시 확인
                </button>
              </Notice>
            )}
            {registered ? (
              <>
                <div className="registered-message">
                  <CheckCircle2 size={18} />
                  이미 신청한 행사예요
                </div>
                <Link className="button button--primary button--full" to="/my/registrations">
                  내 신청 확인
                  <ArrowRight size={17} />
                </Link>
              </>
            ) : (
              <button
                className="button button--primary button--full"
                onClick={startApply}
                disabled={actionDisabled}
              >
                {actionLabel}
                <ArrowUpRight size={18} />
              </button>
            )}
            <p className="reservation-note">잔여 정원은 신청이 완료되는 시점에 확정돼요.</p>
            <div className="reservation-bottom">
              <School size={17} />
              <span>캠퍼스 밖, 새로운 만남을 응원해요.</span>
            </div>
          </div>
          <div className="detail-side-note">
            <span>
              DIFFERENT CAMPUSES.
              <br />
              <strong>ONE CONNECTION.</strong>
            </span>
            <span aria-hidden="true">✳</span>
          </div>
        </aside>
      </div>
      <div className="mobile-reserve">
        <div>
          <small>참가비</small>
          <strong>무료</strong>
        </div>
        {registered ? (
          <Link className="button button--primary" to="/my/registrations">
            내 신청 확인
            <ArrowRight size={17} />
          </Link>
        ) : (
          <button
            className="button button--primary"
            onClick={startApply}
            disabled={actionDisabled}
            aria-label={`모바일 ${actionLabel}`}
          >
            {actionLabel}
            <ArrowUpRight size={17} />
          </button>
        )}
      </div>
      <Dialog
        open={loginOpen}
        onClose={() => setLoginOpen(false)}
        title="로그인하고 행사에 참여해 보세요"
        description="행사는 자유롭게 둘러보고, 참가 신청은 로그인 후 진행할 수 있어요."
      >
        <div className="login-dialog-art" aria-hidden="true">
          <Ticket size={42} strokeWidth={1.4} />
          <span>YOUR NEXT MOMENT</span>
        </div>
        <div className="dialog-actions">
          <button className="button button--secondary" onClick={() => setLoginOpen(false)}>
            계속 둘러보기
          </button>
          <Link className="button button--primary" to={loginPath(returnPath)}>
            로그인하기
            <ArrowRight size={17} />
          </Link>
        </div>
      </Dialog>
      <Dialog
        open={applyOpen}
        onClose={closeApply}
        busy={pending}
        title={confirmed ? '신청이 완료되었어요!' : '참가 신청 정보를 확인해 주세요'}
        description={
          confirmed
            ? '새로운 만남을 향한 첫걸음, 준비되었어요.'
            : '학교명만 입력하면 신청 준비가 끝나요.'
        }
      >
        {confirmed ? (
          <div className="confirmation">
            <span className="confirmation-icon">
              <Check size={35} />
            </span>
            <h3>{event.title}</h3>
            <p>
              {dateTime(event.startsAt)}
              <br />
              {event.venue}
            </p>
            <div className="confirmation-detail">
              <span>참가자</span>
              <strong>{auth.user?.nickname}</strong>
              <span>학교</span>
              <strong>{confirmed.schoolName}</strong>
            </div>
            <Link className="button button--primary button--full" to="/my/registrations">
              내 신청 확인하기
              <ArrowRight size={17} />
            </Link>
            <button className="text-button" onClick={closeApply}>
              행사로 돌아가기
            </button>
          </div>
        ) : (
          <form className="form-stack" onSubmit={(e) => void submit(e)}>
            <div className="apply-event">
              <EventPoster category={event.category} compact />
              <div>
                <span>{categoryLabels[event.category]}</span>
                <h3>{event.title}</h3>
                <p>{dateTime(event.startsAt)}</p>
              </div>
            </div>
            {error && <Notice>{error}</Notice>}
            <label className="field">
              신청자
              <input value={auth.user?.nickname ?? ''} readOnly />
            </label>
            <label className="field">
              학교명<span className="field-required">필수</span>
              <input
                name="schoolName"
                autoComplete="organization"
                placeholder="예: 한국대학교"
                required
                maxLength={80}
                disabled={pending || uncertain}
              />
            </label>
            <div className="form-info">
              <ShieldCheck size={18} />
              <span>무료 개인 신청이며 한 행사에 한 번만 신청할 수 있어요.</span>
            </div>
            {uncertain ? (
              <>
                <Notice tone="info">
                  신청 결과를 확인하지 못했어요. 중복 요청 전 내 신청에서 결과를 먼저 확인해 주세요.
                </Notice>
                <Link className="button button--primary button--full" to="/my/registrations">
                  내 신청에서 확인
                  <ArrowRight size={17} />
                </Link>
              </>
            ) : (
              <button
                type="submit"
                className="button button--primary button--full"
                disabled={pending}
              >
                {pending ? (
                  <>
                    <span className="spinner" />
                    신청 처리 중
                  </>
                ) : (
                  <>
                    무료로 신청 확정하기
                    <ArrowRight size={17} />
                  </>
                )}
              </button>
            )}
          </form>
        )}
      </Dialog>
    </div>
  );
}
