import { useState, type FormEvent } from 'react';
import { ArrowRight, CalendarDays, Plus, Users } from 'lucide-react';
import { Link } from 'react-router-dom';
import { ApiError, errorMessage, post } from '../api/client';
import type {
  AdminEvent,
  Applicant,
  Category,
  CreateEvent,
  EventDetail,
  EventSummary,
  Page,
} from '../api/types';
import { useRemote } from '../hooks/useRemote';
import { categoryLabels, dateTime, seoulInputToInstant, statusLabels } from '../lib/format';
import { Dialog } from '../components/Dialog';
import { EmptyState, ErrorState, Loading, Notice, Pagination } from '../components/UI';

export function AdminPage() {
  const [page, setPage] = useState(0);
  const events = useRemote<Page<AdminEvent>>(`/admin/events?page=${page}&size=12`);
  const [creating, setCreating] = useState(false);
  const [selected, setSelected] = useState<EventSummary>();
  const [message, setMessage] = useState<string>();
  return (
    <div className="container page-space">
      <div className="page-heading">
        <div>
          <span className="section-kicker">HOST YOUR NEXT CONNECTION</span>
          <h1>행사 관리</h1>
          <p>새로운 행사를 열고, 함께할 참가자를 만나보세요.</p>
        </div>
        <button className="button button--primary" onClick={() => setCreating(true)}>
          <Plus size={18} />새 행사 만들기
        </button>
      </div>
      {message && <Notice tone="info">{message}</Notice>}
      <div className="admin-section-title">
        <h2>등록한 행사</h2>
        <span>
          총 <strong>{events.data?.totalElements ?? '—'}</strong>개
        </span>
      </div>
      {events.loading ? (
        <Loading />
      ) : events.error ? (
        <ErrorState error={events.error} onRetry={events.reload} />
      ) : events.data?.items.length ? (
        <>
          <div className="table-scroll">
            <table className="data-table event-table">
              <thead>
                <tr>
                  <th>행사 정보</th>
                  <th>신청 상태</th>
                  <th>신청 인원</th>
                  <th>
                    <span className="sr-only">신청자 확인</span>
                  </th>
                </tr>
              </thead>
              <tbody>
                {events.data.items.map(({ event, availability }) => (
                  <tr key={event.id}>
                    <td>
                      <span className="table-category">{categoryLabels[event.category]}</span>
                      <Link className="table-event-title" to={`/events/${event.id}`}>
                        {event.title}
                      </Link>
                      <span className="table-date">
                        <CalendarDays size={13} />
                        {dateTime(event.startsAt)}
                      </span>
                    </td>
                    <td>
                      <span className={`badge badge--${availability.status.toLowerCase()}`}>
                        {statusLabels[availability.status]}
                      </span>
                    </td>
                    <td>
                      <strong>{availability.registeredCount}</strong>
                      <span className="muted"> / {availability.capacity}명</span>
                    </td>
                    <td>
                      <button
                        className="button button--small button--secondary"
                        onClick={() => setSelected(event)}
                      >
                        <Users size={15} />
                        신청자 보기
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <Pagination page={page} pages={events.data.totalPages} onChange={setPage} />
        </>
      ) : (
        <EmptyState
          title="첫 번째 행사를 열어보세요"
          description="새로운 만남을 만들어갈 행사를 등록해 주세요."
          action={
            <button className="button button--primary" onClick={() => setCreating(true)}>
              <Plus size={17} />
              행사 만들기
            </button>
          }
        />
      )}
      {creating && (
        <CreateEventDialog
          onClose={() => setCreating(false)}
          onCreated={(event) => {
            setCreating(false);
            setPage(0);
            events.reload();
            setMessage(`‘${event.title}’ 행사가 등록되었어요.`);
          }}
        />
      )}
      {selected && <ApplicantsDialog event={selected} onClose={() => setSelected(undefined)} />}
    </div>
  );
}

function CreateEventDialog({
  onClose,
  onCreated,
}: {
  onClose: () => void;
  onCreated: (event: EventDetail) => void;
}) {
  const [pending, setPending] = useState(false);
  const [error, setError] = useState<string>();
  const submit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (pending) return;
    const fields = new FormData(event.currentTarget);
    const text = (name: string) => String(fields.get(name) ?? '').trim();
    setPending(true);
    setError(undefined);
    try {
      const request: CreateEvent = {
        title: text('title'),
        category: text('category') as Category,
        organizer: text('organizer'),
        targetAudience: text('targetAudience'),
        startsAt: seoulInputToInstant(text('startsAt')),
        endsAt: seoulInputToInstant(text('endsAt')),
        venue: text('venue'),
        registrationOpensAt: seoulInputToInstant(text('registrationOpensAt')),
        registrationClosesAt: seoulInputToInstant(text('registrationClosesAt')),
        capacity: Number(text('capacity')),
        description: text('description'),
      };
      if (
        request.startsAt >= request.endsAt ||
        request.registrationOpensAt >= request.registrationClosesAt ||
        request.registrationClosesAt > request.startsAt
      ) {
        setError(
          '행사 시작은 종료보다, 신청 시작은 마감보다 빨라야 해요. 신청 마감은 행사 시작 이전으로 설정해 주세요.',
        );
        return;
      }
      onCreated(await post<EventDetail>('/admin/events', request));
    } catch (cause) {
      setError(
        cause instanceof ApiError && cause.fields.length
          ? cause.fields.map((field) => field.reason).join(' ')
          : errorMessage(cause),
      );
    } finally {
      setPending(false);
    }
  };
  return (
    <Dialog
      open
      onClose={onClose}
      title="새 행사 만들기"
      description="모든 날짜와 시간은 한국 시간(UTC+9) 기준이에요."
      busy={pending}
      wide
    >
      <form className="form-stack" onSubmit={(event) => void submit(event)}>
        {error && <Notice>{error}</Notice>}
        <fieldset disabled={pending} className="form-fieldset">
          <legend>기본 정보</legend>
          <label className="field">
            행사명
            <input name="title" required maxLength={120} placeholder="행사 이름을 입력해 주세요" />
          </label>
          <div className="form-row">
            <label className="field">
              카테고리
              <select name="category" defaultValue="SEMINAR">
                {Object.entries(categoryLabels).map(([value, label]) => (
                  <option value={value} key={value}>
                    {label}
                  </option>
                ))}
              </select>
            </label>
            <label className="field">
              정원
              <input
                name="capacity"
                type="number"
                min={1}
                max={100000}
                step={1}
                defaultValue={100}
                required
              />
            </label>
          </div>
          <label className="field">
            주최
            <input name="organizer" required maxLength={120} placeholder="주최 학교 또는 단체" />
          </label>
          <label className="field">
            참가 대상
            <input name="targetAudience" required maxLength={160} placeholder="예: 전국 대학생" />
          </label>
        </fieldset>
        <fieldset className="form-fieldset" disabled={pending}>
          <legend>행사 일정과 장소</legend>
          <div className="form-row">
            <label className="field">
              행사 시작
              <input name="startsAt" type="datetime-local" required />
            </label>
            <label className="field">
              행사 종료
              <input name="endsAt" type="datetime-local" required />
            </label>
          </div>
          <label className="field">
            장소
            <input name="venue" required maxLength={200} placeholder="행사 장소와 건물 이름" />
          </label>
          <div className="form-row">
            <label className="field">
              신청 시작
              <input name="registrationOpensAt" type="datetime-local" required />
            </label>
            <label className="field">
              신청 마감
              <input name="registrationClosesAt" type="datetime-local" required />
            </label>
          </div>
        </fieldset>
        <fieldset className="form-fieldset" disabled={pending}>
          <legend>행사 소개</legend>
          <label className="field">
            <span className="sr-only">행사 설명</span>
            <textarea
              name="description"
              required
              maxLength={10000}
              rows={6}
              placeholder="어떤 행사인지, 무엇을 준비하면 좋은지 소개해 주세요."
            />
          </label>
        </fieldset>
        <div className="dialog-actions">
          <button
            className="button button--secondary"
            type="button"
            onClick={onClose}
            disabled={pending}
          >
            취소
          </button>
          <button className="button button--primary" type="submit" disabled={pending}>
            {pending ? (
              <>
                <span className="spinner" />
                등록 중
              </>
            ) : (
              <>
                행사 등록하기
                <ArrowRight size={17} />
              </>
            )}
          </button>
        </div>
      </form>
    </Dialog>
  );
}

function ApplicantsDialog({ event, onClose }: { event: EventSummary; onClose: () => void }) {
  const [page, setPage] = useState(0);
  const applicants = useRemote<Page<Applicant>>(
    `/admin/events/${event.id}/registrations?page=${page}&size=12`,
  );
  return (
    <Dialog open onClose={onClose} title="신청자 목록" description={event.title} wide>
      {applicants.loading ? (
        <Loading />
      ) : applicants.error ? (
        <ErrorState error={applicants.error} onRetry={applicants.reload} />
      ) : applicants.data?.items.length ? (
        <>
          <p className="applicant-count">
            함께할 참가자 <strong>{applicants.data.totalElements}명</strong>
          </p>
          <div className="table-scroll">
            <table className="data-table">
              <thead>
                <tr>
                  <th>닉네임</th>
                  <th>학교</th>
                  <th>신청 일시</th>
                </tr>
              </thead>
              <tbody>
                {applicants.data.items.map((person) => (
                  <tr key={person.registrationId}>
                    <td>{person.nickname}</td>
                    <td>{person.schoolName}</td>
                    <td>{dateTime(person.registeredAt)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <Pagination page={page} pages={applicants.data.totalPages} onChange={setPage} />
        </>
      ) : (
        <EmptyState
          title="아직 신청자가 없어요"
          description="새로운 참가자들의 신청을 기다리고 있어요."
        />
      )}
    </Dialog>
  );
}
