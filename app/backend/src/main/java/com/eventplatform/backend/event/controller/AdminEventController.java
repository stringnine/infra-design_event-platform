package com.eventplatform.backend.event.controller;

import com.eventplatform.backend.event.dto.*;
import com.eventplatform.backend.event.service.EventService;
import com.eventplatform.backend.global.response.ApiResponse;
import com.eventplatform.backend.global.response.PageResponse;
import jakarta.validation.Valid;
import jakarta.validation.constraints.*;
import java.net.URI;
import org.springframework.http.CacheControl;
import org.springframework.http.ResponseEntity;
import org.springframework.security.access.prepost.PreAuthorize;
import org.springframework.web.bind.annotation.*;

@RestController
@RequestMapping("/api/admin/events")
@PreAuthorize("hasRole('ADMIN')")
public class AdminEventController {
  private final EventService events;

  public AdminEventController(EventService events) {
    this.events = events;
  }

  @GetMapping
  public ResponseEntity<ApiResponse<PageResponse<AdminEventResponse>>> list(
      @RequestParam(defaultValue = "0") @Min(0) @Max(100000) int page,
      @RequestParam(defaultValue = "12") @Min(1) @Max(50) int size) {
    return ResponseEntity.ok()
        .cacheControl(CacheControl.noStore())
        .body(ApiResponse.success(events.adminList(page, size)));
  }

  @PostMapping
  public ResponseEntity<ApiResponse<EventDetailResponse>> create(
      @Valid @RequestBody CreateEventRequest request) {
    var result = events.create(request);
    return ResponseEntity.created(URI.create("/api/events/" + result.id()))
        .cacheControl(CacheControl.noStore())
        .body(ApiResponse.success(result));
  }
}
