package com.eventplatform.backend;

import static org.assertj.core.api.Assertions.assertThat;

import com.eventplatform.backend.global.config.SecurityProperties;
import com.eventplatform.backend.global.security.AuthCookies;
import com.eventplatform.backend.global.security.JwtService;
import com.eventplatform.backend.user.entity.UserRole;
import java.net.URI;
import java.net.http.HttpClient;
import java.net.http.HttpRequest;
import java.net.http.HttpResponse;
import java.time.Clock;
import java.time.Duration;
import java.time.Instant;
import java.time.ZoneOffset;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.security.oauth2.jwt.JwtEncoder;

class AuthTokenIntegrationTests extends IntegrationTestSupport {
  @Autowired JwtEncoder encoder;
  @Autowired SecurityProperties settings;

  @Test
  void expiredCookieDoesNotBlockPublicBrowsingButCannotAuthenticate() throws Exception {
    var user = fixtureUser(UserRole.USER);
    var clock = Clock.fixed(Instant.now().minus(Duration.ofHours(2)), ZoneOffset.UTC);
    String token = new JwtService(encoder, settings, clock).issue(user).value();
    var client = HttpClient.newHttpClient();
    for (String path : new String[] {"/api/events", "/api/auth/me"}) {
      var request =
          HttpRequest.newBuilder(URI.create("http://localhost:" + port + path))
              .header("Cookie", AuthCookies.ACCESS_COOKIE + "=" + token)
              .GET()
              .build();
      var response = client.send(request, HttpResponse.BodyHandlers.ofString());
      assertThat(response.statusCode()).isEqualTo(path.equals("/api/events") ? 200 : 401);
    }
  }
}
