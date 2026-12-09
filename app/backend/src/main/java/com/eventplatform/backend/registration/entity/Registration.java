package com.eventplatform.backend.registration.entity;

import com.eventplatform.backend.event.entity.Event;
import com.eventplatform.backend.user.entity.User;
import jakarta.persistence.*;
import java.time.Instant;
import java.util.UUID;

@Entity
@Table(name = "registrations")
public class Registration {
  @Id
  @GeneratedValue(strategy = GenerationType.UUID)
  private UUID id;

  @ManyToOne(fetch = FetchType.LAZY, optional = false)
  @JoinColumn(name = "user_id", nullable = false)
  private User user;

  @ManyToOne(fetch = FetchType.LAZY, optional = false)
  @JoinColumn(name = "event_id", nullable = false)
  private Event event;

  @Column(name = "school_name", nullable = false, length = 80)
  private String schoolName;

  @Column(name = "created_at", nullable = false, updatable = false)
  private Instant createdAt;

  protected Registration() {}

  public Registration(User user, Event event, String schoolName, Instant createdAt) {
    this.user = user;
    this.event = event;
    this.schoolName = schoolName;
    this.createdAt = createdAt;
  }

  public UUID getId() {
    return id;
  }

  public User getUser() {
    return user;
  }

  public Event getEvent() {
    return event;
  }

  public String getSchoolName() {
    return schoolName;
  }

  public Instant getCreatedAt() {
    return createdAt;
  }
}
