package com.eventplatform.backend.global.seed;

import com.eventplatform.backend.event.dto.CreateEventRequest;
import com.eventplatform.backend.event.entity.EventCategory;
import com.eventplatform.backend.event.repository.EventRepository;
import com.eventplatform.backend.event.service.EventService;
import com.eventplatform.backend.global.config.SeedProperties;
import com.eventplatform.backend.user.entity.User;
import com.eventplatform.backend.user.entity.UserRole;
import com.eventplatform.backend.user.repository.UserRepository;
import java.nio.charset.StandardCharsets;
import java.time.Clock;
import java.time.temporal.ChronoUnit;
import java.util.Locale;
import org.springframework.boot.ApplicationArguments;
import org.springframework.boot.ApplicationRunner;
import org.springframework.boot.autoconfigure.condition.ConditionalOnProperty;
import org.springframework.context.annotation.Profile;
import org.springframework.security.crypto.password.PasswordEncoder;
import org.springframework.stereotype.Component;
import org.springframework.transaction.annotation.Transactional;

@Component
@Profile("local")
@ConditionalOnProperty(name = "app.seed.enabled", havingValue = "true")
public class LocalSeedRunner implements ApplicationRunner {
  private final UserRepository users;
  private final EventRepository events;
  private final EventService eventService;
  private final PasswordEncoder passwords;
  private final SeedProperties properties;
  private final Clock clock;

  public LocalSeedRunner(
      UserRepository users,
      EventRepository events,
      EventService eventService,
      PasswordEncoder passwords,
      SeedProperties properties,
      Clock clock) {
    this.users = users;
    this.events = events;
    this.eventService = eventService;
    this.passwords = passwords;
    this.properties = properties;
    this.clock = clock;
  }

  @Override
  @Transactional
  public void run(ApplicationArguments args) {
    if (properties.userCount() < 0 || properties.userCount() > 10000)
      throw new IllegalStateException("SEED_USER_COUNT must be between 0 and 10000");
    String adminId = properties.adminLoginId().strip().toLowerCase(Locale.ROOT);
    if (!adminId.matches("[a-z0-9][a-z0-9_]{2,31}"))
      throw new IllegalStateException("Invalid ADMIN_LOGIN_ID");
    validatePassword(properties.adminPassword(), "ADMIN_PASSWORD");
    var existing = users.findByLoginId(adminId);
    if (existing.isPresent() && existing.get().getRole() != UserRole.ADMIN)
      throw new IllegalStateException("ADMIN_LOGIN_ID already belongs to a non-admin account");
    if (existing.isEmpty())
      users.save(
          new User(
              adminId,
              passwords.encode(properties.adminPassword()),
              "테스트관리자",
              UserRole.ADMIN,
              clock.instant()));
    if (properties.userCount() > 0) {
      validatePassword(properties.userPassword(), "SEED_USER_PASSWORD");
      String hash = passwords.encode(properties.userPassword());
      for (int i = 1; i <= properties.userCount(); i++) {
        String id = "testuser%05d".formatted(i);
        if (!users.existsByLoginId(id))
          users.save(new User(id, hash, "테스트참가자%05d".formatted(i), UserRole.USER, clock.instant()));
      }
    }
    if (events.count() == 0) {
      var now = clock.instant().truncatedTo(ChronoUnit.SECONDS);
      for (var category :
          new EventCategory[] {
            EventCategory.SEMINAR, EventCategory.LECTURE, EventCategory.HACKATHON
          }) {
        eventService.create(
            new CreateEventRequest(
                "대학 연합 " + category.name(),
                category,
                "가상대학교 A·B 동아리 연합",
                "전국 대학생",
                now.plus(10, ChronoUnit.DAYS),
                now.plus(10, ChronoUnit.DAYS).plus(5, ChronoUnit.HOURS),
                "가상대학교 A 학생회관",
                now.minus(1, ChronoUnit.HOURS),
                now.plus(7, ChronoUnit.DAYS),
                100,
                "인프라 과제용 가상 행사입니다. 무료 개인 신청이며 실제 개인정보를 사용하지 않습니다."));
      }
    }
  }

  private void validatePassword(String value, String name) {
    if (value == null
        || value.length() < 8
        || value.length() > 64
        || value.getBytes(StandardCharsets.UTF_8).length > 72)
      throw new IllegalStateException(
          name + " must be a local-only password of 8-64 characters (max 72 UTF-8 bytes)");
  }
}
