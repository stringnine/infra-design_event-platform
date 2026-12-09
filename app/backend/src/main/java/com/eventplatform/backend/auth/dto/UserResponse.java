package com.eventplatform.backend.auth.dto;

import com.eventplatform.backend.user.entity.User;
import com.eventplatform.backend.user.entity.UserRole;
import java.util.UUID;

public record UserResponse(UUID id, String loginId, String nickname, UserRole role) {
  public static UserResponse from(User user) {
    return new UserResponse(user.getId(), user.getLoginId(), user.getNickname(), user.getRole());
  }
}
