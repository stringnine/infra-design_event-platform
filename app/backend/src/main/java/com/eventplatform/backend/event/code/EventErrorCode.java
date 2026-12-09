package com.eventplatform.backend.event.code;

import com.eventplatform.backend.global.code.ErrorCode;
import org.springframework.http.HttpStatus;

public enum EventErrorCode implements ErrorCode {
  INVALID_EVENT_DATES(HttpStatus.BAD_REQUEST, "행사 일시와 신청 기간의 순서를 확인해주세요.");
  private final HttpStatus status;
  private final String message;

  EventErrorCode(HttpStatus status, String message) {
    this.status = status;
    this.message = message;
  }

  public HttpStatus status() {
    return status;
  }

  public String message() {
    return message;
  }

  public String code() {
    return name();
  }
}
