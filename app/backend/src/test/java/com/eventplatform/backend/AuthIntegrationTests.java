package com.eventplatform.backend;

import static org.assertj.core.api.Assertions.assertThat;

import com.eventplatform.backend.auth.dto.*;
import com.eventplatform.backend.user.entity.UserRole;
import java.net.http.HttpClient;
import java.util.*;
import org.junit.jupiter.api.Test;

class AuthIntegrationTests extends IntegrationTestSupport {
  @Test
  void authenticatedCookieRequestsStillRequireCsrf() throws Exception {
    var session = login(fixtureUser(UserRole.USER));
    var event = fixtureEvent(10);
    var body = new com.eventplatform.backend.registration.dto.CreateRegistrationRequest("가상대학교");
    var response =
        send(session.client(), "POST", "/api/events/" + event + "/registrations", body, null, null);
    assertThat(response.statusCode()).isEqualTo(403);
    assertThat(json(response).path("code").asText()).isEqualTo("INVALID_CSRF_TOKEN");
  }

  @Test
  void signUpNormalizesIdentityAndNeverExposesPassword() throws Exception {
    var session = anonymous();
    String id = "Member" + UUID.randomUUID().toString().replace("-", "").substring(0, 12);
    var response = post(session, "/api/auth/signup", new SignUpRequest(id, PASSWORD, "테스트참가자"));
    assertThat(response.statusCode()).isEqualTo(201);
    var data = json(response).path("data");
    assertThat(data.path("loginId").asText()).isEqualTo(id.toLowerCase(Locale.ROOT));
    assertThat(data.path("role").asText()).isEqualTo("USER");
    assertThat(data.has("password")).isFalse();
    assertThat(data.has("passwordHash")).isFalse();
    var duplicate =
        post(
            session,
            "/api/auth/signup",
            new SignUpRequest(id.toLowerCase(Locale.ROOT), PASSWORD, "다른닉네임"));
    assertThat(duplicate.statusCode()).isEqualTo(409);
    assertThat(json(duplicate).path("code").asText()).isEqualTo("LOGIN_ID_DUPLICATED");
    var stored = users.findByLoginId(id.toLowerCase(Locale.ROOT)).orElseThrow();
    assertThat(stored.getPasswordHash().equals(PASSWORD)).isFalse();
    assertThat(passwordEncoder.matches(PASSWORD, stored.getPasswordHash())).isTrue();
    var logged = login(id, PASSWORD);
    assertThat(get(logged, "/api/auth/me").statusCode()).isEqualTo(200);
  }

  @Test
  void unknownRoleFieldCannotCreateAnAdministrator() throws Exception {
    var response =
        post(
            anonymous(),
            "/api/auth/signup",
            Map.of(
                "loginId",
                "u" + UUID.randomUUID().toString().substring(0, 10).replace("-", ""),
                "password",
                PASSWORD,
                "nickname",
                "가상회원",
                "role",
                "ADMIN"));
    assertThat(response.statusCode()).isEqualTo(400);
  }

  @Test
  void unsafeRequestsRequireCsrf() throws Exception {
    var response =
        send(
            HttpClient.newHttpClient(),
            "POST",
            "/api/auth/login",
            new LoginRequest("missing", PASSWORD),
            null,
            null);
    assertThat(response.statusCode()).isEqualTo(403);
    assertThat(json(response).path("code").asText()).isEqualTo("INVALID_CSRF_TOKEN");
  }

  @Test
  void wrongCredentialsAreRejected() throws Exception {
    var member = fixtureUser(UserRole.USER);
    var response =
        post(
            anonymous(),
            "/api/auth/login",
            new LoginRequest(member.getLoginId(), UUID.randomUUID().toString()));
    assertThat(response.statusCode()).isEqualTo(401);
    assertThat(json(response).path("code").asText()).isEqualTo("LOGIN_FAILED");
  }

  @Test
  void logoutClearsBrowserAuthenticationAndLoginCanRecover() throws Exception {
    var member = fixtureUser(UserRole.USER);
    var session = login(member);
    assertThat(get(session, "/api/auth/me").statusCode()).isEqualTo(200);
    assertThat(post(session, "/api/auth/logout", null).statusCode()).isEqualTo(204);
    assertThat(get(session, "/api/auth/me").statusCode()).isEqualTo(401);
    assertThat(get(login(member), "/api/auth/me").statusCode()).isEqualTo(200);
  }

  @Test
  void publicBrowsingAndHealthDoNotRequireLoginButAdministrationDoes() throws Exception {
    UUID event = fixtureEvent(10);
    var session = anonymous();
    assertThat(get(session, "/api/events").statusCode()).isEqualTo(200);
    assertThat(get(session, "/api/events/" + event).statusCode()).isEqualTo(200);
    assertThat(get(session, "/api/events/" + event + "/availability").statusCode()).isEqualTo(200);
    var health = get(session, "/actuator/health/liveness");
    assertThat(health.statusCode()).isEqualTo(200);
    assertThat(health.headers().firstValue("X-App-Instance").isPresent()).isTrue();
    assertThat(health.headers().firstValue("X-App-Version").isPresent()).isTrue();
    assertThat(get(session, "/api/registrations/me").statusCode()).isEqualTo(401);
    assertThat(get(login(fixtureUser(UserRole.USER)), "/api/admin/events").statusCode())
        .isEqualTo(403);
    assertThat(get(login(fixtureUser(UserRole.ADMIN)), "/api/admin/events").statusCode())
        .isEqualTo(200);
    assertThat(get(session, "/actuator/metrics").statusCode()).isEqualTo(401);
  }
}
