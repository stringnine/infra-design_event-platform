package com.eventplatform.backend.event.dto;

import com.eventplatform.backend.event.entity.EventCategory;
import jakarta.validation.constraints.*;
import java.time.Instant;

public record CreateEventRequest(
    @NotBlank @Size(max = 120) String title,
    @NotNull EventCategory category,
    @NotBlank @Size(max = 120) String organizer,
    @NotBlank @Size(max = 160) String targetAudience,
    @NotNull Instant startsAt,
    @NotNull Instant endsAt,
    @NotBlank @Size(max = 200) String venue,
    @NotNull Instant registrationOpensAt,
    @NotNull Instant registrationClosesAt,
    @Min(1) @Max(100000) int capacity,
    @NotBlank @Size(max = 10000) String description) {}
