package com.eventplatform.backend.registration.service;

import com.eventplatform.backend.event.entity.RegistrationStatus;
import com.eventplatform.backend.event.repository.EventRepository;
import com.eventplatform.backend.global.code.CommonErrorCode;
import com.eventplatform.backend.global.exception.ApiException;
import com.eventplatform.backend.global.response.PageResponse;
import com.eventplatform.backend.registration.code.RegistrationErrorCode;
import com.eventplatform.backend.registration.dto.*;
import com.eventplatform.backend.registration.entity.Registration;
import com.eventplatform.backend.registration.repository.RegistrationRepository;
import com.eventplatform.backend.user.repository.UserRepository;
import io.micrometer.core.instrument.MeterRegistry;
import java.time.Clock;
import java.util.UUID;
import org.springframework.context.ApplicationEventPublisher;
import org.springframework.data.domain.PageRequest;
import org.springframework.data.domain.Sort;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;
import org.springframework.transaction.event.TransactionalEventListener;

@Service
public class RegistrationService {
  private final RegistrationRepository registrations;
  private final EventRepository events;
  private final UserRepository users;
  private final Clock clock;
  private final ApplicationEventPublisher publisher;
  private final MeterRegistry metrics;

  public RegistrationService(
      RegistrationRepository registrations,
      EventRepository events,
      UserRepository users,
      Clock clock,
      ApplicationEventPublisher publisher,
      MeterRegistry metrics) {
    this.registrations = registrations;
    this.events = events;
    this.users = users;
    this.clock = clock;
    this.publisher = publisher;
    this.metrics = metrics;
  }

  @Transactional(timeout = 10)
  public RegistrationResponse register(
      UUID userId, UUID eventId, CreateRegistrationRequest request) {
    if (!users.existsById(userId)) throw new ApiException(CommonErrorCode.UNAUTHENTICATED);
    var event =
        events
            .findById(eventId)
            .orElseThrow(() -> new ApiException(CommonErrorCode.RESOURCE_NOT_FOUND));
    if (registrations.existsByEventIdAndUserId(eventId, userId))
      throw new ApiException(RegistrationErrorCode.ALREADY_REGISTERED);
    rejectIfUnavailable(event.status(clock.instant()));
    // PostgreSQL serializes the row UPDATE; the capacity/time predicate is evaluated in the DB.
    // A subsequent unique-constraint/insert failure rolls this increment back in the same
    // transaction.
    if (events.reserveSeat(eventId) != 1) {
      if (registrations.existsByEventIdAndUserId(eventId, userId))
        throw new ApiException(RegistrationErrorCode.ALREADY_REGISTERED);
      var current =
          events
              .findById(eventId)
              .orElseThrow(() -> new ApiException(CommonErrorCode.RESOURCE_NOT_FOUND));
      rejectIfUnavailable(current.status(clock.instant()));
      throw new ApiException(RegistrationErrorCode.REGISTRATION_CLOSED);
    }
    var registration =
        registrations.saveAndFlush(
            new Registration(
                users.getReferenceById(userId),
                events.getReferenceById(eventId),
                request.schoolName().strip(),
                clock.instant()));
    var result = RegistrationResponse.from(registration);
    publisher.publishEvent(new RegistrationCompleted());
    return result;
  }

  @Transactional(readOnly = true)
  public PageResponse<RegistrationResponse> mine(UUID userId, UUID eventId, int page, int size) {
    var pageable =
        PageRequest.of(
            page, size, Sort.by("createdAt").descending().and(Sort.by("id").descending()));
    var result =
        eventId == null
            ? registrations.findByUserId(userId, pageable)
            : registrations.findByUserIdAndEventId(userId, eventId, pageable);
    return PageResponse.from(result.map(RegistrationResponse::from));
  }

  @Transactional(readOnly = true)
  public PageResponse<ApplicantResponse> applicants(UUID eventId, int page, int size) {
    if (!events.existsById(eventId)) throw new ApiException(CommonErrorCode.RESOURCE_NOT_FOUND);
    return PageResponse.from(
        registrations
            .findByEventId(
                eventId,
                PageRequest.of(
                    page, size, Sort.by("createdAt").ascending().and(Sort.by("id").ascending())))
            .map(ApplicantResponse::from));
  }

  @TransactionalEventListener
  public void completed(RegistrationCompleted event) {
    metrics.counter("event_platform.registrations.completed").increment();
  }

  private void rejectIfUnavailable(RegistrationStatus status) {
    switch (status) {
      case UPCOMING -> throw new ApiException(RegistrationErrorCode.REGISTRATION_NOT_OPEN);
      case CLOSED -> throw new ApiException(RegistrationErrorCode.REGISTRATION_CLOSED);
      case FULL -> throw new ApiException(RegistrationErrorCode.EVENT_FULL);
      case OPEN -> {}
    }
  }
}
