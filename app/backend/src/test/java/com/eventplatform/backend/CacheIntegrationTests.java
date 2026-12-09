package com.eventplatform.backend;

import static org.assertj.core.api.Assertions.assertThat;

import com.eventplatform.backend.registration.dto.CreateRegistrationRequest;
import com.eventplatform.backend.user.entity.UserRole;
import io.micrometer.core.instrument.MeterRegistry;
import java.util.UUID;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.data.redis.core.StringRedisTemplate;

class CacheIntegrationTests extends IntegrationTestSupport {
  @Autowired StringRedisTemplate redis;
  @Autowired MeterRegistry metrics;

  @Test
  void repeatedMetadataRequestsHitTheSharedCache() throws Exception {
    UUID event = fixtureEvent(10);
    var session = anonymous();
    double before = metrics.counter("event_platform.cache.lookups", "outcome", "hit").count();
    assertThat(get(session, "/api/events/" + event).statusCode()).isEqualTo(200);
    assertThat(Boolean.TRUE.equals(redis.hasKey("event-platform:v1:events:detail:" + event)))
        .isTrue();
    assertThat(get(session, "/api/events/" + event).statusCode()).isEqualTo(200);
    assertThat(metrics.counter("event_platform.cache.lookups", "outcome", "hit").count())
        .isGreaterThan(before);
  }

  @Test
  void cachedMetadataDoesNotFreezeTheLiveCapacity() throws Exception {
    UUID event = fixtureEvent(2);
    var session = anonymous();
    get(session, "/api/events/" + event);
    var before = get(session, "/api/events/" + event + "/availability");
    assertThat(json(before).path("data").path("remaining").asInt()).isEqualTo(2);
    assertThat(
            post(
                    login(fixtureUser(UserRole.USER)),
                    "/api/events/" + event + "/registrations",
                    new CreateRegistrationRequest("가상대학교"))
                .statusCode())
        .isEqualTo(201);
    var after = get(session, "/api/events/" + event + "/availability");
    assertThat(json(after).path("data").path("remaining").asInt()).isEqualTo(1);
    assertThat(json(get(session, "/api/events/" + event)).path("data").has("registeredCount"))
        .isFalse();
  }
}
