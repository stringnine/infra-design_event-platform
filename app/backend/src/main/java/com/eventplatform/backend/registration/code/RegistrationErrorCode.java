package com.eventplatform.backend.registration.code;

import com.eventplatform.backend.global.code.ErrorCode;
import org.springframework.http.HttpStatus;

public enum RegistrationErrorCode implements ErrorCode {
  ALREADY_REGISTERED("이미 신청한 행사입니다."),
  EVENT_FULL("정원이 마감되었습니다."),
  REGISTRATION_NOT_OPEN("신청 시작 전입니다."),
  REGISTRATION_CLOSED("신청 기간이 종료되었습니다.");
  private final String message;

  RegistrationErrorCode(String message) {
    this.message = message;
  }

  public HttpStatus status() {
    return HttpStatus.CONFLICT;
  }

  public String message() {
    return message;
  }

  public String code() {
    return name();
  }
}
