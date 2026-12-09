package com.eventplatform.backend.global.exception;

import com.eventplatform.backend.global.code.CommonErrorCode;
import com.eventplatform.backend.global.code.ErrorCode;
import com.eventplatform.backend.global.response.ApiFieldError;
import com.eventplatform.backend.global.response.ApiResponse;
import com.eventplatform.backend.registration.code.RegistrationErrorCode;
import com.eventplatform.backend.user.code.UserErrorCode;
import org.hibernate.exception.ConstraintViolationException;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.dao.DataIntegrityViolationException;
import org.springframework.dao.TransientDataAccessException;
import org.springframework.http.HttpHeaders;
import org.springframework.http.HttpStatusCode;
import org.springframework.http.ResponseEntity;
import org.springframework.security.access.AccessDeniedException;
import org.springframework.security.core.AuthenticationException;
import org.springframework.web.bind.MethodArgumentNotValidException;
import org.springframework.web.bind.annotation.ExceptionHandler;
import org.springframework.web.bind.annotation.RestControllerAdvice;
import org.springframework.web.context.request.WebRequest;
import org.springframework.web.servlet.mvc.method.annotation.ResponseEntityExceptionHandler;

@RestControllerAdvice
public class GlobalExceptionHandler extends ResponseEntityExceptionHandler {
  private static final Logger log = LoggerFactory.getLogger(GlobalExceptionHandler.class);

  @ExceptionHandler(ApiException.class)
  ResponseEntity<ApiResponse<Void>> business(ApiException ex) {
    return ResponseEntity.status(ex.error().status())
        .body(ApiResponse.error(ex.error(), ex.fields()));
  }

  @ExceptionHandler(DataIntegrityViolationException.class)
  ResponseEntity<ApiResponse<Void>> integrity(DataIntegrityViolationException ex) {
    ErrorCode error = CommonErrorCode.INTERNAL_ERROR;
    for (Throwable cause = ex; cause != null; cause = cause.getCause()) {
      if (cause instanceof ConstraintViolationException constraint) {
        if ("uk_registrations_event_user".equals(constraint.getConstraintName()))
          error = RegistrationErrorCode.ALREADY_REGISTERED;
        if ("uk_users_login_id".equals(constraint.getConstraintName()))
          error = UserErrorCode.LOGIN_ID_DUPLICATED;
      }
    }
    if (error == CommonErrorCode.INTERNAL_ERROR)
      log.error("Database integrity error (details omitted)");
    return ResponseEntity.status(error.status()).body(ApiResponse.error(error));
  }

  @ExceptionHandler(TransientDataAccessException.class)
  ResponseEntity<ApiResponse<Void>> transientFailure(TransientDataAccessException ex) {
    return ResponseEntity.status(503)
        .body(ApiResponse.error(CommonErrorCode.TEMPORARILY_UNAVAILABLE));
  }

  @ExceptionHandler(AuthenticationException.class)
  ResponseEntity<ApiResponse<Void>> authentication(AuthenticationException ex) {
    return ResponseEntity.status(401).body(ApiResponse.error(CommonErrorCode.UNAUTHENTICATED));
  }

  @ExceptionHandler(AccessDeniedException.class)
  ResponseEntity<ApiResponse<Void>> access(AccessDeniedException ex) {
    return ResponseEntity.status(403).body(ApiResponse.error(CommonErrorCode.FORBIDDEN));
  }

  @Override
  protected ResponseEntity<Object> handleMethodArgumentNotValid(
      MethodArgumentNotValidException ex,
      HttpHeaders headers,
      HttpStatusCode status,
      WebRequest request) {
    var errors =
        ex.getBindingResult().getFieldErrors().stream()
            .map(error -> new ApiFieldError(error.getField(), error.getDefaultMessage()))
            .toList();
    return handleExceptionInternal(
        ex, ApiResponse.error(CommonErrorCode.INVALID_REQUEST, errors), headers, status, request);
  }

  @Override
  protected ResponseEntity<Object> handleExceptionInternal(
      Exception ex, Object body, HttpHeaders headers, HttpStatusCode status, WebRequest request) {
    Object response =
        body instanceof ApiResponse<?>
            ? body
            : ApiResponse.error(
                status.is5xxServerError()
                    ? CommonErrorCode.INTERNAL_ERROR
                    : CommonErrorCode.INVALID_REQUEST);
    return super.handleExceptionInternal(ex, response, headers, status, request);
  }

  @ExceptionHandler(Exception.class)
  ResponseEntity<ApiResponse<Void>> unexpected(Exception ex) {
    // Do not log request bodies, credentials, cookies, JWTs, or database values.
    log.error("Unhandled server error type={}", ex.getClass().getSimpleName());
    return ResponseEntity.internalServerError()
        .body(ApiResponse.error(CommonErrorCode.INTERNAL_ERROR));
  }
}
