package com.eventplatform.backend.event.dto;

public record AdminEventResponse(
    EventSummaryResponse event, EventAvailabilityResponse availability) {}
