package com.eventplatform.backend.auth.controller;

import com.eventplatform.backend.auth.dto.CsrfResponse;
import com.eventplatform.backend.global.response.ApiResponse;
import org.springframework.http.CacheControl;
import org.springframework.http.ResponseEntity;
import org.springframework.security.web.csrf.CsrfToken;
import org.springframework.web.bind.annotation.*;

@RestController
@RequestMapping("/api/auth")
public class CsrfController {
  @GetMapping("/csrf")
  public ResponseEntity<ApiResponse<CsrfResponse>> token(CsrfToken csrf) {
    // The JSON token is BREACH-masked; submit it unchanged, together with the cookie.
    return ResponseEntity.ok()
        .cacheControl(CacheControl.noStore())
        .body(ApiResponse.success(new CsrfResponse(csrf.getHeaderName(), csrf.getToken())));
  }
}
