package com.eventplatform.backend.global.security;

import jakarta.servlet.http.HttpServletRequest;
import java.util.Arrays;
import org.springframework.security.oauth2.server.resource.web.BearerTokenResolver;
import org.springframework.stereotype.Component;

@Component
public class CookieTokenResolver implements BearerTokenResolver {
  public String resolve(HttpServletRequest request) {
    String path = request.getServletPath();
    // Public browsing and authentication recovery remain usable with an expired cookie.
    if (("GET".equals(request.getMethod())
            && (path.equals("/api/events") || path.startsWith("/api/events/")))
        || path.equals("/api/auth/csrf")
        || path.equals("/api/auth/signup")
        || path.equals("/api/auth/login")
        || path.equals("/api/auth/logout")
        || path.startsWith("/actuator/health")) return null;
    var cookies = request.getCookies();
    if (cookies == null) return null;
    return Arrays.stream(cookies)
        .filter(cookie -> AuthCookies.ACCESS_COOKIE.equals(cookie.getName()))
        .map(jakarta.servlet.http.Cookie::getValue)
        .findFirst()
        .orElse(null);
  }
}
