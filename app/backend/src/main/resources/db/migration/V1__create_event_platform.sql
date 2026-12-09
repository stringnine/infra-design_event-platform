CREATE TABLE users (
    id UUID PRIMARY KEY,
    login_id VARCHAR(32) NOT NULL,
    password_hash VARCHAR(100) NOT NULL,
    nickname VARCHAR(30) NOT NULL,
    role VARCHAR(16) NOT NULL,
    created_at TIMESTAMPTZ NOT NULL,
    CONSTRAINT uk_users_login_id UNIQUE (login_id),
    CONSTRAINT ck_users_role CHECK (role IN ('USER', 'ADMIN'))
);

CREATE TABLE events (
    id UUID PRIMARY KEY,
    title VARCHAR(120) NOT NULL,
    category VARCHAR(24) NOT NULL,
    organizer VARCHAR(120) NOT NULL,
    target_audience VARCHAR(160) NOT NULL,
    starts_at TIMESTAMPTZ NOT NULL,
    ends_at TIMESTAMPTZ NOT NULL,
    venue VARCHAR(200) NOT NULL,
    registration_opens_at TIMESTAMPTZ NOT NULL,
    registration_closes_at TIMESTAMPTZ NOT NULL,
    capacity INTEGER NOT NULL,
    registered_count INTEGER NOT NULL DEFAULT 0,
    description TEXT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL,
    CONSTRAINT ck_events_category CHECK (category IN ('SEMINAR', 'LECTURE', 'HACKATHON', 'FESTIVAL', 'OTHER')),
    CONSTRAINT ck_events_dates CHECK (starts_at < ends_at),
    CONSTRAINT ck_events_registration_dates CHECK (registration_opens_at < registration_closes_at AND registration_closes_at <= starts_at),
    CONSTRAINT ck_events_capacity CHECK (capacity > 0 AND registered_count >= 0 AND registered_count <= capacity)
);

CREATE TABLE registrations (
    id UUID PRIMARY KEY,
    user_id UUID NOT NULL REFERENCES users(id),
    event_id UUID NOT NULL REFERENCES events(id),
    school_name VARCHAR(80) NOT NULL,
    created_at TIMESTAMPTZ NOT NULL,
    CONSTRAINT uk_registrations_event_user UNIQUE (event_id, user_id)
);

CREATE INDEX ix_events_starts_at ON events (starts_at, id);
CREATE INDEX ix_registrations_user_created ON registrations (user_id, created_at DESC, id);
CREATE INDEX ix_registrations_event_created ON registrations (event_id, created_at, id);
