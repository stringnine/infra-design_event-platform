package com.eventplatform.backend.user.repository;

import com.eventplatform.backend.user.entity.User;
import java.util.Optional;
import java.util.UUID;
import org.springframework.data.jpa.repository.JpaRepository;

public interface UserRepository extends JpaRepository<User, UUID> {
  Optional<User> findByLoginId(String loginId);

  boolean existsByLoginId(String loginId);
}
