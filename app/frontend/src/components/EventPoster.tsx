import { ArrowUpRight, Asterisk } from 'lucide-react';
import type { Category } from '../api/types';

const posterText: Record<Category, { eyebrow: string; lines: [string, string]; note: string }> = {
  SEMINAR: {
    eyebrow: '새로운 생각이 연결되는 순간',
    lines: ['CONNECT', 'THE DOTS.'],
    note: 'UNIVERSITY UNION SEMINAR',
  },
  LECTURE: {
    eyebrow: '오늘의 배움이 내일의 가능성으로',
    lines: ['A NEW', 'PERSPECTIVE.'],
    note: 'IDEAS · PEOPLE · INSPIRATION',
  },
  HACKATHON: {
    eyebrow: '우리의 아이디어를 현실로',
    lines: ['MAKE', 'IT HAPPEN.'],
    note: 'BUILD TOGETHER. GO FURTHER.',
  },
  FESTIVAL: {
    eyebrow: '함께여서 더 특별한 하루',
    lines: ['GOOD', 'TOGETHER.'],
    note: 'YOUR NEXT CAMPUS MOMENT',
  },
  OTHER: {
    eyebrow: '캠퍼스 밖에서 만나는 새로운 시작',
    lines: ['NEXT', 'CHAPTER.'],
    note: 'NEW PEOPLE. NEW POSSIBILITIES.',
  },
};
export function EventPoster({
  category = 'OTHER',
  compact = false,
}: {
  category?: Category;
  compact?: boolean;
}) {
  const content = posterText[category];
  return (
    <div
      className={`event-poster poster--${category.toLowerCase()}${compact ? ' poster--compact' : ''}`}
      aria-hidden="true"
    >
      <div className="poster-top">
        <span>CAMPUS LINK</span>
        <ArrowUpRight size={22} />
      </div>
      <div className="poster-orbit" />
      <Asterisk className="poster-asterisk" strokeWidth={1.3} />
      <div className="poster-copy">
        <span className="poster-eyebrow">{content.eyebrow}</span>
        <strong>
          {content.lines[0]}
          <br />
          {content.lines[1]}
        </strong>
      </div>
      <div className="poster-bottom">
        <span>{content.note}</span>
        <span>↗</span>
      </div>
    </div>
  );
}
