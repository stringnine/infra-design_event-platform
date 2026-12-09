package com.eventplatform.backend.registration.dto;

import com.eventplatform.backend.registration.entity.Registration;
import java.time.Instant;
import java.util.UUID;

public record RegistrationResponse(
    UUID id,
    UUID eventId,
    String eventTitle,
    Instant eventStartsAt,
    String venue,
    String schoolName,
    Instant registeredAt,
    String status) {
  public static RegistrationResponse from(Registration registration) {
    var event = registration.getEvent();
    return new RegistrationResponse(
        registration.getId(),
        event.getId(),
        event.getTitle(),
        event.getStartsAt(),
        event.getVenue(),
        registration.getSchoolName(),
        registration.getCreatedAt(),
        "CONFIRMED");
  }
}
