package com.eventplatform.backend.event.repository;

import com.eventplatform.backend.event.entity.Event;
import java.util.UUID;
import org.springframework.data.jpa.repository.*;
import org.springframework.data.repository.query.Param;

public interface EventRepository extends JpaRepository<Event, UUID> {
  @Modifying(clearAutomatically = true, flushAutomatically = true)
  @Query(
      value =
          """
      UPDATE events SET registered_count = registered_count + 1
      WHERE id = :id AND registered_count < capacity
        AND registration_opens_at <= clock_timestamp()
        AND registration_closes_at > clock_timestamp()
      """,
      nativeQuery = true)
  int reserveSeat(@Param("id") UUID eventId);
}
