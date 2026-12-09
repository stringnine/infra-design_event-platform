package com.eventplatform.backend.global.config;

import java.time.Duration;
import org.springframework.boot.context.properties.ConfigurationProperties;

@ConfigurationProperties("app.cache")
public record CacheProperties(boolean enabled, Duration ttl, Duration retryDelay) {}
