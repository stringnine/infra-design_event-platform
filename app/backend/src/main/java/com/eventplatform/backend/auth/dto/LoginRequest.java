package com.eventplatform.backend.auth.dto;

import jakarta.validation.constraints.*;

public record LoginRequest(
    @NotBlank @Size(max = 32) String loginId, @NotBlank @Size(max = 64) String password) {}
