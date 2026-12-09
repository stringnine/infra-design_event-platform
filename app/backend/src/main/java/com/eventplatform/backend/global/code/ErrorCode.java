package com.eventplatform.backend.global.code;

import org.springframework.http.HttpStatus;

public interface ErrorCode {
  HttpStatus status();

  String message();

  String code();
}
