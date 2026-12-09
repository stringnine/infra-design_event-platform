package com.eventplatform.backend.event.service;

import com.eventplatform.backend.global.config.CacheProperties;
import io.micrometer.core.instrument.MeterRegistry;
import java.time.Clock;
import java.util.ArrayList;
import java.util.Optional;
import java.util.concurrent.atomic.AtomicLong;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.data.redis.core.ScanOptions;
import org.springframework.data.redis.core.StringRedisTemplate;
import org.springframework.stereotype.Component;
import tools.jackson.core.type.TypeReference;
import tools.jackson.databind.ObjectMapper;

@Component
public class EventReadCache {
  private static final Logger log = LoggerFactory.getLogger(EventReadCache.class);
  private static final String PREFIX = "event-platform:v1:";
  private final StringRedisTemplate redis;
  private final ObjectMapper mapper;
  private final CacheProperties properties;
  private final MeterRegistry metrics;
  private final Clock clock;
  private final AtomicLong retryAfter = new AtomicLong();

  public EventReadCache(
      StringRedisTemplate redis,
      ObjectMapper mapper,
      CacheProperties properties,
      MeterRegistry metrics,
      Clock clock) {
    this.redis = redis;
    this.mapper = mapper;
    this.properties = properties;
    this.metrics = metrics;
    this.clock = clock;
    if (properties.ttl().isNegative()
        || properties.ttl().isZero()
        || properties.retryDelay().isNegative())
      throw new IllegalStateException("Cache durations must be positive");
  }

  public <T> Optional<T> get(String key, TypeReference<T> type) {
    if (!available()) {
      record("bypass");
      return Optional.empty();
    }
    try {
      String value = redis.opsForValue().get(PREFIX + key);
      if (value == null) {
        record("miss");
        return Optional.empty();
      }
      T result = mapper.readValue(value, type);
      record("hit");
      return Optional.of(result);
    } catch (Exception ex) {
      failed();
      return Optional.empty();
    }
  }

  public void put(String key, Object value) {
    if (!available()) return;
    try {
      redis.opsForValue().set(PREFIX + key, mapper.writeValueAsString(value), properties.ttl());
    } catch (Exception ex) {
      failed();
    }
  }

  public void evictLists() {
    if (!available()) return;
    try (var cursor =
        redis.scan(ScanOptions.scanOptions().match(PREFIX + "events:page:*").count(100).build())) {
      var batch = new ArrayList<String>(100);
      while (cursor.hasNext()) {
        batch.add(cursor.next());
        if (batch.size() == 100) {
          redis.delete(batch);
          batch.clear();
        }
      }
      if (!batch.isEmpty()) redis.delete(batch);
    } catch (Exception ex) {
      failed();
    }
  }

  private boolean available() {
    return properties.enabled() && clock.millis() >= retryAfter.get();
  }

  private void record(String outcome) {
    metrics.counter("event_platform.cache.lookups", "outcome", outcome).increment();
  }

  private void failed() {
    long now = clock.millis();
    long previous = retryAfter.getAndSet(now + properties.retryDelay().toMillis());
    record("error");
    if (previous <= now) log.warn("Event cache unavailable; using PostgreSQL fallback");
  }
}
