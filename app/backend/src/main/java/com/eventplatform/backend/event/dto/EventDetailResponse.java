package com.eventplatform.backend.event.dto;

import com.eventplatform.backend.event.entity.Event;
import com.eventplatform.backend.event.entity.EventCategory;
import java.time.Instant;
import java.util.UUID;

public record EventDetailResponse(
    UUID id,
    String title,
    EventCategory category,
    String organizer,
    String targetAudience,
    Instant startsAt,
    Instant endsAt,
    String venue,
    Instant registrationOpensAt,
    Instant registrationClosesAt,
    int capacity,
    String description) {
  public static EventDetailResponse from(Event event) {
    return new EventDetailResponse(
        event.getId(),
        event.getTitle(),
        event.getCategory(),
        event.getOrganizer(),
        event.getTargetAudience(),
        event.getStartsAt(),
        event.getEndsAt(),
        event.getVenue(),
        event.getRegistrationOpensAt(),
        event.getRegistrationClosesAt(),
        event.getCapacity(),
        event.getDescription());
  }
}
