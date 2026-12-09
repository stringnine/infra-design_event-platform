package com.eventplatform.backend.global.response;

import com.eventplatform.backend.global.code.ErrorCode;
import java.time.Instant;
import java.util.List;

public record ApiResponse<T>(
    boolean success,
    String code,
    String message,
    T data,
    List<ApiFieldError> errors,
    Instant timestamp) {
  public static <T> ApiResponse<T> success(T data) {
    return new ApiResponse<>(true, "SUCCESS", "요청을 처리했습니다.", data, List.of(), Instant.now());
  }

  public static ApiResponse<Void> error(ErrorCode error, List<ApiFieldError> fields) {
    return new ApiResponse<>(
        false, error.code(), error.message(), null, List.copyOf(fields), Instant.now());
  }

  public static ApiResponse<Void> error(ErrorCode error) {
    return error(error, List.of());
  }
}
