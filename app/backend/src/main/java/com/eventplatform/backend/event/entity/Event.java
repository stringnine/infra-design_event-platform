package com.eventplatform.backend.event.entity;

import com.eventplatform.backend.event.dto.CreateEventRequest;
import jakarta.persistence.*;
import java.time.Instant;
import java.util.UUID;

@Entity
@Table(name = "events")
public class Event {
  @Id
  @GeneratedValue(strategy = GenerationType.UUID)
  private UUID id;

  @Column(nullable = false, length = 120)
  private String title;

  @Enumerated(EnumType.STRING)
  @Column(nullable = false, length = 24)
  private EventCategory category;

  @Column(nullable = false, length = 120)
  private String organizer;

  @Column(name = "target_audience", nullable = false, length = 160)
  private String targetAudience;

  @Column(name = "starts_at", nullable = false)
  private Instant startsAt;

  @Column(name = "ends_at", nullable = false)
  private Instant endsAt;

  @Column(nullable = false, length = 200)
  private String venue;

  @Column(name = "registration_opens_at", nullable = false)
  private Instant registrationOpensAt;

  @Column(name = "registration_closes_at", nullable = false)
  private Instant registrationClosesAt;

  @Column(nullable = false)
  private int capacity;

  @Column(name = "registered_count", nullable = false)
  private int registeredCount;

  @Column(nullable = false, columnDefinition = "text")
  private String description;

  @Column(name = "created_at", nullable = false, updatable = false)
  private Instant createdAt;

  protected Event() {}

  public Event(CreateEventRequest request, Instant now) {
    this.title = request.title().strip();
    this.category = request.category();
    this.organizer = request.organizer().strip();
    this.targetAudience = request.targetAudience().strip();
    this.startsAt = request.startsAt();
    this.endsAt = request.endsAt();
    this.venue = request.venue().strip();
    this.registrationOpensAt = request.registrationOpensAt();
    this.registrationClosesAt = request.registrationClosesAt();
    this.capacity = request.capacity();
    this.description = request.description().strip();
    this.createdAt = now;
  }

  public RegistrationStatus status(Instant now) {
    if (now.isBefore(registrationOpensAt)) return RegistrationStatus.UPCOMING;
    if (!now.isBefore(registrationClosesAt)) return RegistrationStatus.CLOSED;
    return registeredCount >= capacity ? RegistrationStatus.FULL : RegistrationStatus.OPEN;
  }

  public UUID getId() {
    return id;
  }

  public String getTitle() {
    return title;
  }

  public EventCategory getCategory() {
    return category;
  }

  public String getOrganizer() {
    return organizer;
  }

  public String getTargetAudience() {
    return targetAudience;
  }

  public Instant getStartsAt() {
    return startsAt;
  }

  public Instant getEndsAt() {
    return endsAt;
  }

  public String getVenue() {
    return venue;
  }

  public Instant getRegistrationOpensAt() {
    return registrationOpensAt;
  }

  public Instant getRegistrationClosesAt() {
    return registrationClosesAt;
  }

  public int getCapacity() {
    return capacity;
  }

  public int getRegisteredCount() {
    return registeredCount;
  }

  public String getDescription() {
    return description;
  }
}
