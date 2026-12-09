package com.eventplatform.backend.registration.repository;

import com.eventplatform.backend.registration.entity.Registration;
import java.util.UUID;
import org.springframework.data.domain.*;
import org.springframework.data.jpa.repository.*;

public interface RegistrationRepository extends JpaRepository<Registration, UUID> {
  boolean existsByEventIdAndUserId(UUID eventId, UUID userId);

  long countByEventId(UUID eventId);

  @EntityGraph(attributePaths = "event")
  Page<Registration> findByUserId(UUID userId, Pageable pageable);

  @EntityGraph(attributePaths = "event")
  Page<Registration> findByUserIdAndEventId(UUID userId, UUID eventId, Pageable pageable);

  @EntityGraph(attributePaths = "user")
  Page<Registration> findByEventId(UUID eventId, Pageable pageable);
}
