package com.eventplatform.backend.event.controller;

import com.eventplatform.backend.event.dto.*;
import com.eventplatform.backend.event.service.EventService;
import com.eventplatform.backend.global.response.ApiResponse;
import com.eventplatform.backend.global.response.PageResponse;
import jakarta.validation.constraints.*;
import java.util.UUID;
import org.springframework.http.CacheControl;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.*;

@RestController
@RequestMapping("/api/events")
public class EventController {
  private final EventService events;

  public EventController(EventService events) {
    this.events = events;
  }

  @GetMapping
  public ResponseEntity<ApiResponse<PageResponse<EventSummaryResponse>>> list(
      @RequestParam(defaultValue = "0") @Min(0) @Max(100000) int page,
      @RequestParam(defaultValue = "12") @Min(1) @Max(50) int size) {
    return ResponseEntity.ok()
        .cacheControl(CacheControl.noStore())
        .body(ApiResponse.success(events.list(page, size)));
  }

  @GetMapping("/{eventId}")
  public ResponseEntity<ApiResponse<EventDetailResponse>> detail(@PathVariable UUID eventId) {
    return ResponseEntity.ok()
        .cacheControl(CacheControl.noStore())
        .body(ApiResponse.success(events.detail(eventId)));
  }

  @GetMapping("/{eventId}/availability")
  public ResponseEntity<ApiResponse<EventAvailabilityResponse>> availability(
      @PathVariable UUID eventId) {
    return ResponseEntity.ok()
        .cacheControl(CacheControl.noStore())
        .body(ApiResponse.success(events.availability(eventId)));
  }
}
