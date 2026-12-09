package com.eventplatform.backend.registration.dto;

import jakarta.validation.constraints.*;

public record CreateRegistrationRequest(@NotBlank @Size(max = 80) String schoolName) {}
