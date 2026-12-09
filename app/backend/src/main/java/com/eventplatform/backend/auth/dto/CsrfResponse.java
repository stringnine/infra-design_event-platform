package com.eventplatform.backend.auth.dto;

public record CsrfResponse(String headerName, String token) {}
