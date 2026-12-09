package com.eventplatform.backend;

import static org.assertj.core.api.Assertions.*;

import com.eventplatform.backend.event.dto.CreateEventRequest;
import com.eventplatform.backend.event.entity.EventCategory;
import com.eventplatform.backend.event.repository.EventRepository;
import com.eventplatform.backend.registration.dto.CreateRegistrationRequest;
import com.eventplatform.backend.registration.entity.Registration;
import com.eventplatform.backend.registration.repository.RegistrationRepository;
import com.eventplatform.backend.user.entity.User;
import com.eventplatform.backend.user.entity.UserRole;
import java.time.*;
import java.util.*;
import java.util.concurrent.*;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.dao.DataIntegrityViolationException;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.transaction.PlatformTransactionManager;
import org.springframework.transaction.support.TransactionTemplate;

class RegistrationIntegrationTests extends IntegrationTestSupport {
  @Autowired EventRepository events;
  @Autowired RegistrationRepository registrations;
  @Autowired JdbcTemplate jdbc;
  @Autowired PlatformTransactionManager transactionManager;

  @Test
  void registrationIsOwnedByAuthenticatedUserAndApplicantsAreAdminOnly() throws Exception {
    UUID event = fixtureEvent(10);
    var member = fixtureUser(UserRole.USER);
    var session = login(member);
    var response =
        post(
            session,
            "/api/events/" + event + "/registrations",
            new CreateRegistrationRequest("가상대학교 A"));
    assertThat(response.statusCode()).isEqualTo(201);
    var mine = get(session, "/api/registrations/me?eventId=" + event);
    assertThat(json(mine).path("data").path("totalElements").asLong()).isEqualTo(1);
    var another = get(login(fixtureUser(UserRole.USER)), "/api/registrations/me?eventId=" + event);
    assertThat(json(another).path("data").path("totalElements").asLong()).isZero();
    assertThat(get(session, "/api/admin/events/" + event + "/registrations").statusCode())
        .isEqualTo(403);
    var applicants =
        get(login(fixtureUser(UserRole.ADMIN)), "/api/admin/events/" + event + "/registrations");
    assertThat(applicants.statusCode()).isEqualTo(200);
    assertThat(json(applicants).path("data").path("items").get(0).path("schoolName").asText())
        .isEqualTo("가상대학교 A");
    var duplicated =
        post(
            session,
            "/api/events/" + event + "/registrations",
            new CreateRegistrationRequest("가상대학교 A"));
    assertThat(duplicated.statusCode()).isEqualTo(409);
    assertThat(json(duplicated).path("code").asText()).isEqualTo("ALREADY_REGISTERED");
    reconcile(event, 1);
  }

  @Test
  void invalidAndForgedInputDoesNotConsumeCapacity() throws Exception {
    UUID event = fixtureEvent(10);
    var session = login(fixtureUser(UserRole.USER));
    assertThat(
            post(session, "/api/events/" + event + "/registrations", Map.of("schoolName", " "))
                .statusCode())
        .isEqualTo(400);
    assertThat(
            post(
                    session,
                    "/api/events/" + event + "/registrations",
                    Map.of("schoolName", "가상대학교", "userId", UUID.randomUUID()))
                .statusCode())
        .isEqualTo(400);
    reconcile(event, 0);
  }

  @Test
  void registrationWindowsAreEnforced() throws Exception {
    var session = login(fixtureUser(UserRole.USER));
    UUID upcoming =
        fixtureEvent(10, Instant.now().plusSeconds(60), Instant.now().plusSeconds(3600));
    UUID closed =
        fixtureEvent(10, Instant.now().minusSeconds(3600), Instant.now().minusSeconds(60));
    var first =
        post(
            session,
            "/api/events/" + upcoming + "/registrations",
            new CreateRegistrationRequest("가상대학교"));
    var second =
        post(
            session,
            "/api/events/" + closed + "/registrations",
            new CreateRegistrationRequest("가상대학교"));
    assertThat(json(first).path("code").asText()).isEqualTo("REGISTRATION_NOT_OPEN");
    assertThat(json(second).path("code").asText()).isEqualTo("REGISTRATION_CLOSED");
    reconcile(upcoming, 0);
    reconcile(closed, 0);
  }

  @Test
  void simultaneousDifferentUsersNeverExceedCapacity() throws Exception {
    UUID event = fixtureEvent(5);
    var sessions = new ArrayList<Session>();
    for (int i = 0; i < 20; i++) sessions.add(login(fixtureUser(UserRole.USER)));
    var results = concurrent(event, sessions);
    assertThat(results.stream().filter(code -> code == 201).count()).isEqualTo(5);
    assertThat(results.stream().filter(code -> code == 409).count()).isEqualTo(15);
    reconcile(event, 5);
    var availability = get(anonymous(), "/api/events/" + event + "/availability");
    assertThat(json(availability).path("data").path("remaining").asInt()).isZero();
    assertThat(json(availability).path("data").path("status").asText()).isEqualTo("FULL");
  }

  @Test
  void simultaneousSameUserCreatesOnlyOneRegistrationAndOneSeat() throws Exception {
    UUID event = fixtureEvent(30);
    var session = login(fixtureUser(UserRole.USER));
    var results = concurrent(event, Collections.nCopies(20, session));
    assertThat(results.stream().filter(code -> code == 201).count()).isEqualTo(1);
    assertThat(results.stream().filter(code -> code == 409).count()).isEqualTo(19);
    reconcile(event, 1);
  }

  @Test
  void databaseInsertFailureRollsBackTheSeatIncrement() throws Exception {
    UUID event = fixtureEvent(10);
    User member = fixtureUser(UserRole.USER);
    assertThat(
            post(
                    login(member),
                    "/api/events/" + event + "/registrations",
                    new CreateRegistrationRequest("가상대학교"))
                .statusCode())
        .isEqualTo(201);
    var transaction = new TransactionTemplate(transactionManager);
    assertThatThrownBy(
            () ->
                transaction.executeWithoutResult(
                    status -> {
                      assertThat(events.reserveSeat(event)).isEqualTo(1);
                      registrations.saveAndFlush(
                          new Registration(
                              users.getReferenceById(member.getId()),
                              events.getReferenceById(event),
                              "가상대학교",
                              Instant.now()));
                    }))
        .isInstanceOf(DataIntegrityViolationException.class);
    reconcile(event, 1);
  }

  @Test
  void administratorCanCreateAnEventAndInvalidDatesAreRejected() throws Exception {
    var admin = login(fixtureUser(UserRole.ADMIN));
    var starts = Instant.now().plus(Duration.ofDays(10));
    var request =
        new CreateEventRequest(
            "가상 행사",
            EventCategory.LECTURE,
            "가상 주최",
            "전국 대학생",
            starts,
            starts.plusSeconds(3600),
            "가상 강당",
            Instant.now().minusSeconds(60),
            Instant.now().plusSeconds(3600),
            100,
            "가상 행사 안내");
    var created = post(admin, "/api/admin/events", request);
    assertThat(created.statusCode()).isEqualTo(201);
    String id = json(created).path("data").path("id").asText();
    assertThat(get(anonymous(), "/api/events/" + id).statusCode()).isEqualTo(200);
    var invalid =
        new CreateEventRequest(
            request.title(),
            request.category(),
            request.organizer(),
            request.targetAudience(),
            starts,
            starts.minusSeconds(1),
            request.venue(),
            request.registrationOpensAt(),
            request.registrationClosesAt(),
            100,
            request.description());
    assertThat(post(admin, "/api/admin/events", invalid).statusCode()).isEqualTo(400);
  }

  private List<Integer> concurrent(UUID event, List<Session> sessions) throws Exception {
    var executor = Executors.newFixedThreadPool(12);
    var gate = new CountDownLatch(1);
    try {
      var futures = new ArrayList<Future<Integer>>();
      for (Session session : sessions)
        futures.add(
            executor.submit(
                () -> {
                  gate.await();
                  return post(
                          session,
                          "/api/events/" + event + "/registrations",
                          new CreateRegistrationRequest("가상대학교"))
                      .statusCode();
                }));
      gate.countDown();
      var codes = new ArrayList<Integer>();
      for (var future : futures) codes.add(future.get(30, TimeUnit.SECONDS));
      return codes;
    } finally {
      executor.shutdownNow();
      executor.awaitTermination(5, TimeUnit.SECONDS);
    }
  }

  private void reconcile(UUID event, int count) {
    assertThat(
            jdbc.queryForObject(
                "SELECT registered_count FROM events WHERE id=?", Integer.class, event))
        .isEqualTo(count);
    assertThat(registrations.countByEventId(event)).isEqualTo(count);
  }
}
