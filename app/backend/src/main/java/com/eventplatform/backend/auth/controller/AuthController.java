package com.eventplatform.backend.auth.controller;

import com.eventplatform.backend.auth.dto.*;
import com.eventplatform.backend.auth.service.AuthService;
import com.eventplatform.backend.global.response.ApiResponse;
import com.eventplatform.backend.global.security.AuthCookies;
import com.eventplatform.backend.global.security.JwtService;
import jakarta.servlet.http.HttpServletRequest;
import jakarta.servlet.http.HttpServletResponse;
import jakarta.validation.Valid;
import java.net.URI;
import java.util.UUID;
import org.springframework.http.CacheControl;
import org.springframework.http.ResponseEntity;
import org.springframework.security.core.annotation.AuthenticationPrincipal;
import org.springframework.security.oauth2.jwt.Jwt;
import org.springframework.security.web.csrf.CookieCsrfTokenRepository;
import org.springframework.web.bind.annotation.*;

@RestController
@RequestMapping("/api/auth")
public class AuthController {
  private final AuthService auth;
  private final JwtService jwt;
  private final AuthCookies cookies;
  private final CookieCsrfTokenRepository csrf;

  public AuthController(
      AuthService auth, JwtService jwt, AuthCookies cookies, CookieCsrfTokenRepository csrf) {
    this.auth = auth;
    this.jwt = jwt;
    this.cookies = cookies;
    this.csrf = csrf;
  }

  @PostMapping("/signup")
  public ResponseEntity<ApiResponse<UserResponse>> signUp(
      @Valid @RequestBody SignUpRequest request) {
    var user = auth.signUp(request);
    return ResponseEntity.created(URI.create("/api/auth/me"))
        .cacheControl(CacheControl.noStore())
        .body(ApiResponse.success(user));
  }

  @PostMapping("/login")
  public ResponseEntity<ApiResponse<LoginResponse>> login(
      @Valid @RequestBody LoginRequest request,
      HttpServletRequest servletRequest,
      HttpServletResponse response) {
    var user = auth.authenticate(request);
    var token = jwt.issue(user);
    cookies.set(response, token.value());
    csrf.saveToken(null, servletRequest, response);
    return ResponseEntity.ok()
        .cacheControl(CacheControl.noStore())
        .body(ApiResponse.success(new LoginResponse(UserResponse.from(user), token.expiresAt())));
  }

  @PostMapping("/logout")
  public ResponseEntity<Void> logout(HttpServletRequest request, HttpServletResponse response) {
    cookies.clear(response);
    csrf.saveToken(null, request, response);
    return ResponseEntity.noContent().cacheControl(CacheControl.noStore()).build();
  }

  @GetMapping("/me")
  public ResponseEntity<ApiResponse<UserResponse>> me(@AuthenticationPrincipal Jwt principal) {
    return ResponseEntity.ok()
        .cacheControl(CacheControl.noStore())
        .body(ApiResponse.success(auth.current(UUID.fromString(principal.getSubject()))));
  }
}
