package com.eventplatform.backend.auth.dto;

import jakarta.validation.constraints.*;

public record SignUpRequest(
    @NotBlank
        @Pattern(regexp = "[A-Za-z0-9][A-Za-z0-9_]{2,31}", message = "아이디는 영문·숫자·밑줄 3~32자로 입력해주세요.")
        String loginId,
    @NotBlank @Size(min = 8, max = 64, message = "비밀번호는 8~64자로 입력해주세요.") String password,
    @NotBlank @Size(max = 30, message = "닉네임은 30자 이하로 입력해주세요.") String nickname) {}
