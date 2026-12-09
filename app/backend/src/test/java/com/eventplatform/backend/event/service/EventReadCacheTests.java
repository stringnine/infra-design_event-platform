package com.eventplatform.backend.event.service;

import static org.assertj.core.api.Assertions.*;
import static org.mockito.Mockito.*;

import com.eventplatform.backend.global.config.CacheProperties;
import io.micrometer.core.instrument.simple.SimpleMeterRegistry;
import java.time.*;
import org.junit.jupiter.api.Test;
import org.springframework.data.redis.core.*;
import tools.jackson.core.type.TypeReference;
import tools.jackson.databind.ObjectMapper;

class EventReadCacheTests {
  @Test
  void disabledCacheNeverContactsRedis() {
    var redis = mock(StringRedisTemplate.class);
    var cache =
        new EventReadCache(
            redis,
            new ObjectMapper(),
            new CacheProperties(false, Duration.ofSeconds(60), Duration.ofSeconds(5)),
            new SimpleMeterRegistry(),
            Clock.systemUTC());
    assertThat(cache.get("sample", new TypeReference<String>() {})).isEmpty();
    cache.put("sample", "value");
    cache.evictLists();
    verifyNoInteractions(redis);
  }

  @Test
  void redisFailureOpensShortBypassAndDoesNotFailRequests() {
    var redis = mock(StringRedisTemplate.class);
    @SuppressWarnings("unchecked")
    ValueOperations<String, String> values = mock(ValueOperations.class);
    when(redis.opsForValue()).thenReturn(values);
    when(values.get(anyString())).thenThrow(new IllegalStateException("simulated outage"));
    var clock = Clock.fixed(Instant.now(), ZoneOffset.UTC);
    var cache =
        new EventReadCache(
            redis,
            new ObjectMapper(),
            new CacheProperties(true, Duration.ofSeconds(60), Duration.ofSeconds(5)),
            new SimpleMeterRegistry(),
            clock);
    assertThat(cache.get("sample", new TypeReference<String>() {})).isEmpty();
    assertThat(cache.get("sample", new TypeReference<String>() {})).isEmpty();
    assertThatCode(() -> cache.put("sample", "value")).doesNotThrowAnyException();
    verify(values, times(1)).get(anyString());
  }
}
