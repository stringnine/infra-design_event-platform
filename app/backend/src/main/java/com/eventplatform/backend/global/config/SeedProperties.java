package com.eventplatform.backend.global.config;

import org.springframework.boot.context.properties.ConfigurationProperties;

@ConfigurationProperties("app.seed")
public record SeedProperties(
    boolean enabled,
    String adminLoginId,
    String adminPassword,
    int userCount,
    String userPassword) {}
