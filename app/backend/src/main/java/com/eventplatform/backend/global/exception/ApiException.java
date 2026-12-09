package com.eventplatform.backend.global.exception;

import com.eventplatform.backend.global.code.ErrorCode;
import com.eventplatform.backend.global.response.ApiFieldError;
import java.util.List;

public class ApiException extends RuntimeException {
  private final ErrorCode error;
  private final List<ApiFieldError> fields;

  public ApiException(ErrorCode error) {
    this(error, List.of());
  }

  public ApiException(ErrorCode error, List<ApiFieldError> fields) {
    super(error.code());
    this.error = error;
    this.fields = List.copyOf(fields);
  }

  public ErrorCode error() {
    return error;
  }

  public List<ApiFieldError> fields() {
    return fields;
  }
}
