package com.eventplatform.backend.global.security;

import com.eventplatform.backend.global.config.SecurityProperties;
import jakarta.servlet.http.HttpServletResponse;
import org.springframework.http.HttpHeaders;
import org.springframework.http.ResponseCookie;
import org.springframework.stereotype.Component;

@Component
public class AuthCookies {
  public static final String ACCESS_COOKIE = "EVENT_ACCESS_TOKEN";
  private final SecurityProperties properties;

  public AuthCookies(SecurityProperties properties) {
    this.properties = properties;
  }

  public void set(HttpServletResponse response, String value) {
    response.addHeader(
        HttpHeaders.SET_COOKIE, cookie(value).maxAge(properties.tokenTtl()).build().toString());
  }

  public void clear(HttpServletResponse response) {
    response.addHeader(HttpHeaders.SET_COOKIE, cookie("").maxAge(0).build().toString());
  }

  private ResponseCookie.ResponseCookieBuilder cookie(String value) {
    return ResponseCookie.from(ACCESS_COOKIE, value)
        .httpOnly(true)
        .secure(properties.cookieSecure())
        .sameSite("Lax")
        .path("/api");
  }
}
