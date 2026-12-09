package com.eventplatform.backend.registration.controller;

import com.eventplatform.backend.global.response.*;
import com.eventplatform.backend.registration.dto.*;
import com.eventplatform.backend.registration.service.RegistrationService;
import jakarta.validation.Valid;
import jakarta.validation.constraints.*;
import java.net.URI;
import java.util.UUID;
import org.springframework.http.CacheControl;
import org.springframework.http.ResponseEntity;
import org.springframework.security.core.annotation.AuthenticationPrincipal;
import org.springframework.security.oauth2.jwt.Jwt;
import org.springframework.web.bind.annotation.*;

@RestController
public class RegistrationController {
  private final RegistrationService registrations;

  public RegistrationController(RegistrationService registrations) {
    this.registrations = registrations;
  }

  @PostMapping("/api/events/{eventId}/registrations")
  public ResponseEntity<ApiResponse<RegistrationResponse>> register(
      @AuthenticationPrincipal Jwt principal,
      @PathVariable UUID eventId,
      @Valid @RequestBody CreateRegistrationRequest request) {
    var result = registrations.register(UUID.fromString(principal.getSubject()), eventId, request);
    return ResponseEntity.created(URI.create("/api/registrations/me?eventId=" + eventId))
        .cacheControl(CacheControl.noStore())
        .body(ApiResponse.success(result));
  }

  @GetMapping("/api/registrations/me")
  public ResponseEntity<ApiResponse<PageResponse<RegistrationResponse>>> mine(
      @AuthenticationPrincipal Jwt principal,
      @RequestParam(required = false) UUID eventId,
      @RequestParam(defaultValue = "0") @Min(0) @Max(100000) int page,
      @RequestParam(defaultValue = "12") @Min(1) @Max(50) int size) {
    return ResponseEntity.ok()
        .cacheControl(CacheControl.noStore())
        .body(
            ApiResponse.success(
                registrations.mine(UUID.fromString(principal.getSubject()), eventId, page, size)));
  }
}
