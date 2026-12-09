package com.eventplatform.backend.registration.dto;

import com.eventplatform.backend.registration.entity.Registration;
import java.time.Instant;
import java.util.UUID;

public record ApplicantResponse(
    UUID registrationId, String nickname, String schoolName, Instant registeredAt) {
  public static ApplicantResponse from(Registration registration) {
    return new ApplicantResponse(
        registration.getId(),
        registration.getUser().getNickname(),
        registration.getSchoolName(),
        registration.getCreatedAt());
  }
}
