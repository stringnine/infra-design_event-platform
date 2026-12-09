package com.eventplatform.backend.auth.service;

import com.eventplatform.backend.auth.code.AuthErrorCode;
import com.eventplatform.backend.auth.dto.*;
import com.eventplatform.backend.global.code.CommonErrorCode;
import com.eventplatform.backend.global.exception.ApiException;
import com.eventplatform.backend.global.response.ApiFieldError;
import com.eventplatform.backend.user.code.UserErrorCode;
import com.eventplatform.backend.user.entity.User;
import com.eventplatform.backend.user.entity.UserRole;
import com.eventplatform.backend.user.repository.UserRepository;
import io.micrometer.core.instrument.MeterRegistry;
import java.nio.charset.StandardCharsets;
import java.time.Clock;
import java.util.List;
import java.util.Locale;
import java.util.UUID;
import org.springframework.security.crypto.password.PasswordEncoder;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

@Service
public class AuthService {
  private final UserRepository users;
  private final PasswordEncoder passwords;
  private final Clock clock;
  private final MeterRegistry metrics;
  private final String dummyHash;

  public AuthService(
      UserRepository users, PasswordEncoder passwords, Clock clock, MeterRegistry metrics) {
    this.users = users;
    this.passwords = passwords;
    this.clock = clock;
    this.metrics = metrics;
    this.dummyHash = passwords.encode(UUID.randomUUID().toString());
  }

  @Transactional
  public UserResponse signUp(SignUpRequest request) {
    String loginId = normalize(request.loginId());
    if (request.password().getBytes(StandardCharsets.UTF_8).length > 72)
      throw new ApiException(
          CommonErrorCode.INVALID_REQUEST,
          List.of(new ApiFieldError("password", "비밀번호의 UTF-8 길이는 72바이트 이하여야 합니다.")));
    if (users.existsByLoginId(loginId)) throw new ApiException(UserErrorCode.LOGIN_ID_DUPLICATED);
    var user =
        new User(
            loginId,
            passwords.encode(request.password()),
            request.nickname().strip(),
            UserRole.USER,
            clock.instant());
    return UserResponse.from(users.saveAndFlush(user));
  }

  @Transactional(readOnly = true)
  public User authenticate(LoginRequest request) {
    var user = users.findByLoginId(normalize(request.loginId()));
    boolean valid =
        request.password().getBytes(StandardCharsets.UTF_8).length <= 72
            && passwords.matches(
                request.password(), user.map(User::getPasswordHash).orElse(dummyHash));
    if (user.isEmpty() || !valid) {
      metrics.counter("event_platform.auth.logins", "outcome", "failure").increment();
      throw new ApiException(AuthErrorCode.LOGIN_FAILED);
    }
    metrics.counter("event_platform.auth.logins", "outcome", "success").increment();
    return user.get();
  }

  @Transactional(readOnly = true)
  public UserResponse current(UUID id) {
    return UserResponse.from(
        users.findById(id).orElseThrow(() -> new ApiException(CommonErrorCode.UNAUTHENTICATED)));
  }

  private String normalize(String value) {
    return value.strip().toLowerCase(Locale.ROOT);
  }
}
