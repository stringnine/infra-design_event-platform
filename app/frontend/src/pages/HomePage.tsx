import { useState } from 'react';
import {
  ArrowDown,
  ArrowUpRight,
  CodeXml,
  GraduationCap,
  Mic,
  Sparkles,
  Users,
} from 'lucide-react';
import type { EventSummary, Page } from '../api/types';
import { useRemote } from '../hooks/useRemote';
import { EventCard } from '../components/EventCard';
import { EmptyState, ErrorState, Pagination } from '../components/UI';

const categories = [
  { icon: Mic, label: '함께 나누는 세미나' },
  { icon: GraduationCap, label: '시야를 넓히는 강연' },
  { icon: CodeXml, label: '가능성을 만드는 해커톤' },
  { icon: Sparkles, label: '우리만의 캠퍼스 축제' },
];
export function HomePage() {
  const [page, setPage] = useState(0);
  const events = useRemote<Page<EventSummary>>(`/events?page=${page}&size=12`);
  return (
    <>
      <section className="home-hero">
        <div className="container">
          <div className="hero-banner">
            <div className="hero-copy">
              <div className="eyebrow">
                <span />
                BETTER TOGETHER, BEYOND CAMPUS
              </div>
              <h1>
                캠퍼스를 넘어,
                <br />
                가능성을 만나다<span>.</span>
              </h1>
              <p>
                새로운 배움, 함께하는 도전, 오래 남을 만남.
                <br />
                우리의 다음 이야기가 여기서 시작돼요.
              </p>
              <a className="button button--dark" href="#events">
                나의 다음 행사 찾기
                <ArrowUpRight size={18} />
              </a>
              <div className="hero-caption">
                <span className="tiny-avatars">
                  <i>↗</i>
                  <i>✳</i>
                  <i>+</i>
                </span>
                <span>누구나 연결되는 대학 연합 행사</span>
              </div>
            </div>
            <div className="hero-art" aria-hidden="true">
              <div className="hero-ring hero-ring--one" />
              <div className="hero-ring hero-ring--two" />
              <div className="hero-ticket">
                <div className="ticket-brand">
                  CAMPUS LINK<span>↗</span>
                </div>
                <strong>
                  YOUR
                  <br />
                  NEXT
                  <br />
                  <span>MOMENT.</span>
                </strong>
                <div className="ticket-stub">
                  <span>PASS TO NEW POSSIBILITIES</span>
                  <div className="ticket-barcode" />
                </div>
              </div>
              <div className="hero-sticker">
                <Users size={18} />
                <span>
                  다른 캠퍼스,
                  <br />
                  <strong>같은 가능성.</strong>
                </span>
              </div>
              <span className="hero-plus hero-plus--one">✳</span>
              <span className="hero-plus hero-plus--two">+</span>
            </div>
          </div>
          <ul className="category-strip">
            {categories.map(({ icon: Icon, label }) => (
              <li key={label}>
                <span>
                  <Icon size={22} strokeWidth={1.6} />
                </span>
                {label}
              </li>
            ))}
          </ul>
        </div>
      </section>
      <section id="events" className="container events-section">
        <div className="section-heading">
          <div>
            <div className="section-kicker">DISCOVER YOUR NEXT</div>
            <h2>지금, 함께할 수 있는 행사</h2>
            <p>취향에 맞는 만남을 발견하고 새로운 경험을 시작해 보세요.</p>
          </div>
          <span className="event-count">
            전체 <strong>{events.data?.totalElements ?? '—'}</strong>개<ArrowDown size={15} />
          </span>
        </div>
        {events.loading ? (
          <div className="event-grid" aria-label="행사 목록 불러오는 중" aria-busy="true">
            {[0, 1, 2].map((n) => (
              <div className="skeleton-card" key={n}>
                <div className="skeleton skeleton-poster" />
                <div className="skeleton skeleton-line" />
                <div className="skeleton skeleton-line short" />
              </div>
            ))}
          </div>
        ) : events.error ? (
          <ErrorState error={events.error} onRetry={events.reload} />
        ) : events.data?.items.length ? (
          <>
            <div className="event-grid">
              {events.data.items.map((event) => (
                <EventCard key={event.id} event={event} />
              ))}
            </div>
            <Pagination
              page={page}
              pages={events.data.totalPages}
              onChange={(next) => {
                setPage(next);
                document.getElementById('events')?.scrollIntoView({ behavior: 'smooth' });
              }}
            />
          </>
        ) : (
          <EmptyState
            title="곧 새로운 행사가 찾아와요"
            description="등록된 행사가 아직 없어요. 다음 만남을 조금만 기다려 주세요."
          />
        )}
      </section>
      <section className="container">
        <div className="community-banner">
          <span className="community-symbol" aria-hidden="true">
            ↗
          </span>
          <div>
            <span className="section-kicker">A LITTLE OUTSIDE YOUR CAMPUS</span>
            <h2>
              익숙한 캠퍼스 밖에서,
              <br className="mobile-only" /> 더 넓은 우리를 만나보세요.
            </h2>
            <p>세미나부터 해커톤까지. 새로운 경험의 시작을 함께해요.</p>
          </div>
          <span className="community-label">배움 · 도전 · 연결</span>
        </div>
      </section>
    </>
  );
}
