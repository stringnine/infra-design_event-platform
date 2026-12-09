package com.eventplatform.backend.global.security;

import com.eventplatform.backend.global.config.SecurityProperties;
import com.eventplatform.backend.user.entity.User;
import java.time.Clock;
import java.time.Instant;
import java.time.temporal.ChronoUnit;
import org.springframework.security.oauth2.jose.jws.MacAlgorithm;
import org.springframework.security.oauth2.jwt.JwsHeader;
import org.springframework.security.oauth2.jwt.JwtClaimsSet;
import org.springframework.security.oauth2.jwt.JwtEncoder;
import org.springframework.security.oauth2.jwt.JwtEncoderParameters;
import org.springframework.stereotype.Service;

@Service
public class JwtService {
  private final JwtEncoder encoder;
  private final SecurityProperties properties;
  private final Clock clock;

  public JwtService(JwtEncoder encoder, SecurityProperties properties, Clock clock) {
    this.encoder = encoder;
    this.properties = properties;
    this.clock = clock;
  }

  public IssuedToken issue(User user) {
    Instant now = clock.instant().truncatedTo(ChronoUnit.SECONDS);
    Instant expiresAt = now.plus(properties.tokenTtl());
    var claims =
        JwtClaimsSet.builder()
            .issuer(properties.issuer())
            .audience(java.util.List.of(properties.audience()))
            .subject(user.getId().toString())
            .issuedAt(now)
            .expiresAt(expiresAt)
            .claim("role", user.getRole().name())
            .build();
    var header = JwsHeader.with(MacAlgorithm.HS256).build();
    return new IssuedToken(
        encoder.encode(JwtEncoderParameters.from(header, claims)).getTokenValue(), expiresAt);
  }

  public record IssuedToken(String value, Instant expiresAt) {}
}
