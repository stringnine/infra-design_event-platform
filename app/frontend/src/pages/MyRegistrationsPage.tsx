import { useState } from 'react';
import { ArrowRight, CalendarDays, Check, MapPin, School, Ticket } from 'lucide-react';
import { Link } from 'react-router-dom';
import type { Page, Registration } from '../api/types';
import { useAuth } from '../auth/useAuth';
import { useRemote } from '../hooks/useRemote';
import { dateTime, fullDate } from '../lib/format';
import { EventPoster } from '../components/EventPoster';
import { EmptyState, ErrorState, Loading, Pagination } from '../components/UI';

export function MyRegistrationsPage() {
  const { user } = useAuth();
  const [page, setPage] = useState(0);
  const records = useRemote<Page<Registration>>(`/registrations/me?page=${page}&size=12`);
  return (
    <div className="container page-space">
      <div className="page-heading">
        <div>
          <span className="section-kicker">MY CAMPUS MOMENTS</span>
          <h1>내 신청</h1>
          <p>{user?.nickname} 님의 새로운 경험이 기다리고 있어요.</p>
        </div>
        <div className="summary-count">
          <Ticket size={19} />
          <span>
            총 신청<strong>{records.data?.totalElements ?? '—'}</strong>건
          </span>
        </div>
      </div>
      {records.loading ? (
        <Loading />
      ) : records.error ? (
        <ErrorState error={records.error} onRetry={records.reload} />
      ) : records.data?.items.length ? (
        <>
          <div className="registration-list">
            {records.data.items.map((record) => (
              <article className="registration-card" key={record.id}>
                <Link
                  className="registration-art"
                  to={`/events/${record.eventId}`}
                  tabIndex={-1}
                  aria-hidden="true"
                >
                  <EventPoster compact />
                </Link>
                <div className="registration-content">
                  <span className="badge badge--open">
                    <Check size={13} />
                    신청 완료
                  </span>
                  <Link to={`/events/${record.eventId}`} className="registration-title">
                    {record.eventTitle}
                  </Link>
                  <div className="registration-meta">
                    <span>
                      <CalendarDays size={16} />
                      {dateTime(record.eventStartsAt)}
                    </span>
                    <span>
                      <MapPin size={16} />
                      {record.venue}
                    </span>
                    <span>
                      <School size={16} />
                      {record.schoolName}
                    </span>
                  </div>
                  <div className="registration-bottom">
                    <span>{fullDate(record.registeredAt)} 신청</span>
                    <Link to={`/events/${record.eventId}`}>
                      행사 자세히 보기
                      <ArrowRight size={15} />
                    </Link>
                  </div>
                </div>
              </article>
            ))}
          </div>
          <Pagination page={page} pages={records.data.totalPages} onChange={setPage} />
        </>
      ) : (
        <EmptyState
          title="아직 신청한 행사가 없어요"
          description="관심 있는 행사를 찾아 나의 첫 캠퍼스 밖 경험을 시작해 보세요."
          action={
            <Link className="button button--primary" to="/">
              행사 둘러보기
              <ArrowRight size={17} />
            </Link>
          }
        />
      )}
    </div>
  );
}
