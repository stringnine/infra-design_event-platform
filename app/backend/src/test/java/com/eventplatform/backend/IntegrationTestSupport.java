package com.eventplatform.backend;

import static org.assertj.core.api.Assertions.assertThat;

import com.eventplatform.backend.auth.dto.LoginRequest;
import com.eventplatform.backend.event.dto.CreateEventRequest;
import com.eventplatform.backend.event.entity.EventCategory;
import com.eventplatform.backend.event.service.EventService;
import com.eventplatform.backend.user.entity.User;
import com.eventplatform.backend.user.entity.UserRole;
import com.eventplatform.backend.user.repository.UserRepository;
import java.net.*;
import java.net.http.*;
import java.security.SecureRandom;
import java.time.*;
import java.util.*;
import org.junit.jupiter.api.Tag;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.boot.test.web.server.LocalServerPort;
import org.springframework.security.crypto.password.PasswordEncoder;
import org.springframework.test.context.ActiveProfiles;
import org.springframework.test.context.DynamicPropertyRegistry;
import org.springframework.test.context.DynamicPropertySource;
import org.testcontainers.containers.GenericContainer;
import org.testcontainers.postgresql.PostgreSQLContainer;
import org.testcontainers.utility.DockerImageName;
import tools.jackson.databind.JsonNode;
import tools.jackson.databind.ObjectMapper;

@SpringBootTest(webEnvironment = SpringBootTest.WebEnvironment.RANDOM_PORT)
@ActiveProfiles("test")
@Tag("integration")
abstract class IntegrationTestSupport {
  // Initialized only when integration tests start. One pair per test JVM, cleaned up by Ryuk.
  static class Containers {
    static final PostgreSQLContainer POSTGRES =
        new PostgreSQLContainer("postgres:17.11")
            .withUsername("integration_user")
            .withPassword(UUID.randomUUID().toString());
    static final GenericContainer<?> VALKEY =
        new GenericContainer<>(DockerImageName.parse("valkey/valkey:8.1.12"))
            .withExposedPorts(6379);

    static {
      POSTGRES.start();
      VALKEY.start();
    }
  }

  static final String PASSWORD = UUID.randomUUID().toString();
  private static final String JWT_KEY = randomKey();

  @DynamicPropertySource
  static void properties(DynamicPropertyRegistry registry) {
    registry.add("spring.datasource.url", Containers.POSTGRES::getJdbcUrl);
    registry.add("spring.datasource.username", Containers.POSTGRES::getUsername);
    registry.add("spring.datasource.password", Containers.POSTGRES::getPassword);
    registry.add("spring.data.redis.host", Containers.VALKEY::getHost);
    registry.add("spring.data.redis.port", () -> Containers.VALKEY.getMappedPort(6379));
    registry.add("app.security.jwt-secret-base64", () -> JWT_KEY);
    registry.add("app.security.cookie-secure", () -> false);
    registry.add("app.cache.enabled", () -> true);
    registry.add("app.seed.enabled", () -> false);
  }

  @LocalServerPort int port;
  @Autowired ObjectMapper mapper;
  @Autowired UserRepository users;
  @Autowired PasswordEncoder passwordEncoder;
  @Autowired EventService eventService;
  String sharedPasswordHash;

  User fixtureUser(UserRole role) {
    if (sharedPasswordHash == null) sharedPasswordHash = passwordEncoder.encode(PASSWORD);
    return users.saveAndFlush(
        new User(
            "u" + UUID.randomUUID().toString().replace("-", "").substring(0, 20),
            sharedPasswordHash,
            "가상참가자",
            role,
            Instant.now()));
  }

  UUID fixtureEvent(int capacity) {
    return fixtureEvent(capacity, Instant.now().minusSeconds(60), Instant.now().plusSeconds(3600));
  }

  UUID fixtureEvent(int capacity, Instant opens, Instant closes) {
    var starts = Instant.now().plus(Duration.ofDays(10));
    return eventService
        .create(
            new CreateEventRequest(
                "가상 행사 " + UUID.randomUUID(),
                EventCategory.SEMINAR,
                "가상대학교 A·B 연합",
                "전국 대학생",
                starts,
                starts.plusSeconds(3600),
                "가상대학교 A 강당",
                opens,
                closes,
                capacity,
                "통합 테스트용 가상 행사입니다."))
        .id();
  }

  Session anonymous() throws Exception {
    var jar = new CookieManager(null, CookiePolicy.ACCEPT_ALL);
    var client =
        HttpClient.newBuilder().cookieHandler(jar).connectTimeout(Duration.ofSeconds(5)).build();
    var response = send(client, "GET", "/api/auth/csrf", null, null, null);
    assertThat(response.statusCode()).isEqualTo(200);
    var data = json(response).path("data");
    return new Session(client, data.path("headerName").asText(), data.path("token").asText());
  }

  Session login(User user) throws Exception {
    return login(user.getLoginId(), PASSWORD);
  }

  Session login(String loginId, String password) throws Exception {
    var session = anonymous();
    var response = post(session, "/api/auth/login", new LoginRequest(loginId, password));
    assertThat(response.statusCode()).isEqualTo(200);
    var refresh = get(session, "/api/auth/csrf");
    var data = json(refresh).path("data");
    return new Session(
        session.client(), data.path("headerName").asText(), data.path("token").asText());
  }

  HttpResponse<String> get(Session session, String path) throws Exception {
    return send(session.client(), "GET", path, null, null, null);
  }

  HttpResponse<String> post(Session session, String path, Object body) throws Exception {
    return send(session.client(), "POST", path, body, session.headerName(), session.token());
  }

  HttpResponse<String> send(
      HttpClient client, String method, String path, Object body, String headerName, String token)
      throws Exception {
    var builder =
        HttpRequest.newBuilder(URI.create("http://localhost:" + port + path))
            .timeout(Duration.ofSeconds(30))
            .header("Accept", "application/json");
    if (headerName != null) builder.header(headerName, token);
    if (body == null) builder.method(method, HttpRequest.BodyPublishers.noBody());
    else
      builder
          .header("Content-Type", "application/json")
          .method(method, HttpRequest.BodyPublishers.ofString(mapper.writeValueAsString(body)));
    return client.send(builder.build(), HttpResponse.BodyHandlers.ofString());
  }

  JsonNode json(HttpResponse<String> response) {
    return mapper.readTree(response.body());
  }

  record Session(HttpClient client, String headerName, String token) {}

  private static String randomKey() {
    byte[] bytes = new byte[32];
    new SecureRandom().nextBytes(bytes);
    return Base64.getEncoder().encodeToString(bytes);
  }
}
