package com.eventplatform.backend.event.dto;

import com.eventplatform.backend.event.entity.Event;
import com.eventplatform.backend.event.entity.RegistrationStatus;
import java.time.Instant;
import java.util.UUID;

public record EventAvailabilityResponse(
    UUID eventId,
    int capacity,
    int registeredCount,
    int remaining,
    RegistrationStatus status,
    Instant serverTime,
    Instant registrationOpensAt,
    Instant registrationClosesAt) {
  public static EventAvailabilityResponse from(Event event, Instant now) {
    return new EventAvailabilityResponse(
        event.getId(),
        event.getCapacity(),
        event.getRegisteredCount(),
        event.getCapacity() - event.getRegisteredCount(),
        event.status(now),
        now,
        event.getRegistrationOpensAt(),
        event.getRegistrationClosesAt());
  }
}
