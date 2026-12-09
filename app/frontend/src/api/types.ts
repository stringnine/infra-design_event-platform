export type Role = 'USER' | 'ADMIN';
export interface User {
  id: string;
  loginId: string;
  nickname: string;
  role: Role;
}
export interface FieldError {
  field: string;
  reason: string;
}
export interface ApiEnvelope<T> {
  success: boolean;
  code: string;
  message: string;
  data: T;
  errors: FieldError[];
  timestamp: string;
}
export interface Page<T> {
  items: T[];
  page: number;
  size: number;
  totalElements: number;
  totalPages: number;
}
export type Category = 'SEMINAR' | 'LECTURE' | 'HACKATHON' | 'FESTIVAL' | 'OTHER';
export type RegistrationStatus = 'UPCOMING' | 'OPEN' | 'FULL' | 'CLOSED';
export interface EventSummary {
  id: string;
  title: string;
  category: Category;
  organizer: string;
  startsAt: string;
  endsAt: string;
  venue: string;
  registrationOpensAt: string;
  registrationClosesAt: string;
  capacity: number;
}
export interface EventDetail extends EventSummary {
  targetAudience: string;
  description: string;
}
export interface Availability {
  eventId: string;
  capacity: number;
  registeredCount: number;
  remaining: number;
  status: RegistrationStatus;
  serverTime: string;
  registrationOpensAt: string;
  registrationClosesAt: string;
}
export interface Registration {
  id: string;
  eventId: string;
  eventTitle: string;
  eventStartsAt: string;
  venue: string;
  schoolName: string;
  registeredAt: string;
  status: 'CONFIRMED';
}
export interface AdminEvent {
  event: EventSummary;
  availability: Availability;
}
export interface Applicant {
  registrationId: string;
  nickname: string;
  schoolName: string;
  registeredAt: string;
}
export interface CreateEvent {
  title: string;
  category: Category;
  organizer: string;
  targetAudience: string;
  startsAt: string;
  endsAt: string;
  venue: string;
  registrationOpensAt: string;
  registrationClosesAt: string;
  capacity: number;
  description: string;
}
