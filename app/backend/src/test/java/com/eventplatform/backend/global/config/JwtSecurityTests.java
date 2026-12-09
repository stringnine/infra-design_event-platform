package com.eventplatform.backend.global.config;

import static org.assertj.core.api.Assertions.*;
import static org.mockito.Mockito.*;

import com.eventplatform.backend.global.security.JwtService;
import com.eventplatform.backend.user.entity.*;
import java.security.SecureRandom;
import java.time.*;
import java.util.*;
import org.junit.jupiter.api.Test;
import org.springframework.security.oauth2.jwt.*;

class JwtSecurityTests {
  private final SecurityConfig config = new SecurityConfig();

  private SecurityProperties properties(String issuer, String audience) {
    byte[] bytes = new byte[32];
    new SecureRandom().nextBytes(bytes);
    return new SecurityProperties(
        Base64.getEncoder().encodeToString(bytes), issuer, audience, Duration.ofMinutes(30), false);
  }

  @Test
  void signedTokenCarriesOnlyRequiredIdentityAndExpiration() {
    var settings = properties("event-platform", "event-platform-api");
    var key = config.jwtKey(settings);
    var user = mock(User.class);
    UUID id = UUID.randomUUID();
    when(user.getId()).thenReturn(id);
    when(user.getRole()).thenReturn(UserRole.USER);
    var service = new JwtService(config.jwtEncoder(key), settings, Clock.systemUTC());
    var token = config.jwtDecoder(key, settings).decode(service.issue(user).value());
    assertThat(token.getSubject()).isEqualTo(id.toString());
    assertThat(token.getClaimAsString("role")).isEqualTo("USER");
    assertThat(token.getClaims().containsKey("password")).isFalse();
    assertThat(token.getExpiresAt()).isAfter(Instant.now());
  }

  @Test
  void expiredTokenIsRejected() {
    var settings = properties("event-platform", "event-platform-api");
    var key = config.jwtKey(settings);
    var user = mock(User.class);
    when(user.getId()).thenReturn(UUID.randomUUID());
    when(user.getRole()).thenReturn(UserRole.USER);
    var oldClock = Clock.fixed(Instant.now().minus(Duration.ofHours(2)), ZoneOffset.UTC);
    String token = new JwtService(config.jwtEncoder(key), settings, oldClock).issue(user).value();
    assertThatThrownBy(() -> config.jwtDecoder(key, settings).decode(token))
        .isInstanceOf(JwtException.class);
  }

  @Test
  void tokenSignedWithDifferentKeyIsRejected() {
    var settings = properties("event-platform", "event-platform-api");
    var other = properties("event-platform", "event-platform-api");
    var user = mock(User.class);
    when(user.getId()).thenReturn(UUID.randomUUID());
    when(user.getRole()).thenReturn(UserRole.USER);
    String token =
        new JwtService(config.jwtEncoder(config.jwtKey(other)), other, Clock.systemUTC())
            .issue(user)
            .value();
    assertThatThrownBy(() -> config.jwtDecoder(config.jwtKey(settings), settings).decode(token))
        .isInstanceOf(JwtException.class);
  }

  @Test
  void wrongAudienceIsRejected() {
    var settings = properties("event-platform", "event-platform-api");
    var key = config.jwtKey(settings);
    var user = mock(User.class);
    when(user.getId()).thenReturn(UUID.randomUUID());
    when(user.getRole()).thenReturn(UserRole.USER);
    var wrong =
        new SecurityProperties(
            settings.jwtSecretBase64(),
            settings.issuer(),
            "another-api",
            settings.tokenTtl(),
            false);
    String token =
        new JwtService(config.jwtEncoder(key), wrong, Clock.systemUTC()).issue(user).value();
    assertThatThrownBy(() -> config.jwtDecoder(key, settings).decode(token))
        .isInstanceOf(JwtException.class);
  }

  @Test
  void weakSigningKeyIsRejected() {
    var weak =
        new SecurityProperties(
            Base64.getEncoder().encodeToString(new byte[8]),
            "event-platform",
            "event-platform-api",
            Duration.ofMinutes(30),
            false);
    assertThatThrownBy(() -> config.jwtKey(weak)).isInstanceOf(IllegalStateException.class);
  }
}
