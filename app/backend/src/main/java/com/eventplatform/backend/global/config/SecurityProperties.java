package com.eventplatform.backend.global.config;

import java.time.Duration;
import org.springframework.boot.context.properties.ConfigurationProperties;

@ConfigurationProperties("app.security")
public record SecurityProperties(
    String jwtSecretBase64,
    String issuer,
    String audience,
    Duration tokenTtl,
    boolean cookieSecure) {}
