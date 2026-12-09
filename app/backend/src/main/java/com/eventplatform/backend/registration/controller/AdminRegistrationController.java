package com.eventplatform.backend.registration.controller;

import com.eventplatform.backend.global.response.*;
import com.eventplatform.backend.registration.dto.ApplicantResponse;
import com.eventplatform.backend.registration.service.RegistrationService;
import jakarta.validation.constraints.*;
import java.util.UUID;
import org.springframework.http.CacheControl;
import org.springframework.http.ResponseEntity;
import org.springframework.security.access.prepost.PreAuthorize;
import org.springframework.web.bind.annotation.*;

@RestController
@RequestMapping("/api/admin/events/{eventId}/registrations")
@PreAuthorize("hasRole('ADMIN')")
public class AdminRegistrationController {
  private final RegistrationService registrations;

  public AdminRegistrationController(RegistrationService registrations) {
    this.registrations = registrations;
  }

  @GetMapping
  public ResponseEntity<ApiResponse<PageResponse<ApplicantResponse>>> list(
      @PathVariable UUID eventId,
      @RequestParam(defaultValue = "0") @Min(0) @Max(100000) int page,
      @RequestParam(defaultValue = "20") @Min(1) @Max(50) int size) {
    return ResponseEntity.ok()
        .cacheControl(CacheControl.noStore())
        .body(ApiResponse.success(registrations.applicants(eventId, page, size)));
  }
}
