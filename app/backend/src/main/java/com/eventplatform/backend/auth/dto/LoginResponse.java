package com.eventplatform.backend.auth.dto;

import java.time.Instant;

public record LoginResponse(UserResponse user, Instant expiresAt) {}
