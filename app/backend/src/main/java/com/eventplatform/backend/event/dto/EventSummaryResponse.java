package com.eventplatform.backend.event.dto;

import com.eventplatform.backend.event.entity.Event;
import com.eventplatform.backend.event.entity.EventCategory;
import java.time.Instant;
import java.util.UUID;

public record EventSummaryResponse(
    UUID id,
    String title,
    EventCategory category,
    String organizer,
    Instant startsAt,
    Instant endsAt,
    String venue,
    Instant registrationOpensAt,
    Instant registrationClosesAt,
    int capacity) {
  public static EventSummaryResponse from(Event event) {
    return new EventSummaryResponse(
        event.getId(),
        event.getTitle(),
        event.getCategory(),
        event.getOrganizer(),
        event.getStartsAt(),
        event.getEndsAt(),
        event.getVenue(),
        event.getRegistrationOpensAt(),
        event.getRegistrationClosesAt(),
        event.getCapacity());
  }
}
