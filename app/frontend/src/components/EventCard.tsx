import { ArrowUpRight, CalendarDays, MapPin } from 'lucide-react';
import { Link } from 'react-router-dom';
import type { EventSummary } from '../api/types';
import { categoryLabels, dateTime } from '../lib/format';
import { EventPoster } from './EventPoster';

export function EventCard({ event }: { event: EventSummary }) {
  return (
    <Link className="event-card" to={`/events/${event.id}`}>
      <div className="event-card-art">
        <EventPoster category={event.category} />
        <span className="poster-badge">무료 행사</span>
      </div>
      <div className="event-card-content">
        <div className="event-card-category">
          {categoryLabels[event.category]}
          <span>대학 연합</span>
        </div>
        <h3>{event.title}</h3>
        <p className="event-organizer">{event.organizer}</p>
        <div className="event-card-meta">
          <span>
            <CalendarDays size={15} />
            {dateTime(event.startsAt)}
          </span>
          <span>
            <MapPin size={15} />
            {event.venue}
          </span>
        </div>
        <div className="event-card-bottom">
          <strong>무료</strong>
          <span>
            자세히 보기
            <ArrowUpRight size={16} />
          </span>
        </div>
      </div>
    </Link>
  );
}
