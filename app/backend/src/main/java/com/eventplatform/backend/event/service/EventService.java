package com.eventplatform.backend.event.service;

import com.eventplatform.backend.event.code.EventErrorCode;
import com.eventplatform.backend.event.dto.*;
import com.eventplatform.backend.event.entity.Event;
import com.eventplatform.backend.event.repository.EventRepository;
import com.eventplatform.backend.global.code.CommonErrorCode;
import com.eventplatform.backend.global.exception.ApiException;
import com.eventplatform.backend.global.response.PageResponse;
import java.time.Clock;
import java.util.UUID;
import org.springframework.context.ApplicationEventPublisher;
import org.springframework.data.domain.PageRequest;
import org.springframework.data.domain.Sort;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;
import org.springframework.transaction.event.TransactionalEventListener;
import tools.jackson.core.type.TypeReference;

@Service
public class EventService {
  private final EventRepository events;
  private final EventReadCache cache;
  private final Clock clock;
  private final ApplicationEventPublisher publisher;

  public EventService(
      EventRepository events,
      EventReadCache cache,
      Clock clock,
      ApplicationEventPublisher publisher) {
    this.events = events;
    this.cache = cache;
    this.clock = clock;
    this.publisher = publisher;
  }

  @Transactional(readOnly = true)
  public PageResponse<EventSummaryResponse> list(int page, int size) {
    String key = "events:page:" + page + ":" + size;
    var cached = cache.get(key, new TypeReference<PageResponse<EventSummaryResponse>>() {});
    if (cached.isPresent()) return cached.get();
    var result =
        PageResponse.from(events.findAll(pageRequest(page, size)).map(EventSummaryResponse::from));
    cache.put(key, result);
    return result;
  }

  @Transactional(readOnly = true)
  public EventDetailResponse detail(UUID id) {
    String key = "events:detail:" + id;
    var cached = cache.get(key, new TypeReference<EventDetailResponse>() {});
    if (cached.isPresent()) return cached.get();
    var result = EventDetailResponse.from(find(id));
    cache.put(key, result);
    return result;
  }

  @Transactional(readOnly = true)
  public EventAvailabilityResponse availability(UUID id) {
    // Capacity and eligibility are deliberately excluded from the metadata cache.
    return EventAvailabilityResponse.from(find(id), clock.instant());
  }

  @Transactional(readOnly = true)
  public PageResponse<AdminEventResponse> adminList(int page, int size) {
    var now = clock.instant();
    return PageResponse.from(
        events
            .findAll(pageRequest(page, size))
            .map(
                event ->
                    new AdminEventResponse(
                        EventSummaryResponse.from(event),
                        EventAvailabilityResponse.from(event, now))));
  }

  @Transactional
  public EventDetailResponse create(CreateEventRequest request) {
    if (!request.startsAt().isBefore(request.endsAt())
        || !request.registrationOpensAt().isBefore(request.registrationClosesAt())
        || request.registrationClosesAt().isAfter(request.startsAt()))
      throw new ApiException(EventErrorCode.INVALID_EVENT_DATES);
    var event = events.saveAndFlush(new Event(request, clock.instant()));
    publisher.publishEvent(new EventCreated(event.getId()));
    return EventDetailResponse.from(event);
  }

  @TransactionalEventListener
  public void eventCreated(EventCreated event) {
    cache.evictLists();
  }

  private Event find(UUID id) {
    return events
        .findById(id)
        .orElseThrow(() -> new ApiException(CommonErrorCode.RESOURCE_NOT_FOUND));
  }

  private PageRequest pageRequest(int page, int size) {
    return PageRequest.of(
        page, size, Sort.by("startsAt").ascending().and(Sort.by("id").ascending()));
  }
}
