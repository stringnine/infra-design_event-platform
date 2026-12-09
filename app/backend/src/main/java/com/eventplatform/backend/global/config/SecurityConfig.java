package com.eventplatform.backend.global.config;

import com.eventplatform.backend.global.code.CommonErrorCode;
import com.eventplatform.backend.global.response.ApiResponse;
import com.eventplatform.backend.global.security.CookieTokenResolver;
import com.nimbusds.jose.jwk.source.ImmutableSecret;
import java.util.Base64;
import java.util.List;
import java.util.UUID;
import javax.crypto.SecretKey;
import javax.crypto.spec.SecretKeySpec;
import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Configuration;
import org.springframework.http.HttpMethod;
import org.springframework.http.MediaType;
import org.springframework.security.config.annotation.method.configuration.EnableMethodSecurity;
import org.springframework.security.config.annotation.web.builders.HttpSecurity;
import org.springframework.security.config.annotation.web.configurers.AbstractHttpConfigurer;
import org.springframework.security.config.http.SessionCreationPolicy;
import org.springframework.security.core.authority.SimpleGrantedAuthority;
import org.springframework.security.crypto.bcrypt.BCryptPasswordEncoder;
import org.springframework.security.crypto.password.PasswordEncoder;
import org.springframework.security.oauth2.core.DelegatingOAuth2TokenValidator;
import org.springframework.security.oauth2.core.OAuth2Error;
import org.springframework.security.oauth2.core.OAuth2TokenValidator;
import org.springframework.security.oauth2.core.OAuth2TokenValidatorResult;
import org.springframework.security.oauth2.jose.jws.MacAlgorithm;
import org.springframework.security.oauth2.jwt.Jwt;
import org.springframework.security.oauth2.jwt.JwtDecoder;
import org.springframework.security.oauth2.jwt.JwtEncoder;
import org.springframework.security.oauth2.jwt.JwtValidators;
import org.springframework.security.oauth2.jwt.NimbusJwtDecoder;
import org.springframework.security.oauth2.jwt.NimbusJwtEncoder;
import org.springframework.security.oauth2.server.resource.authentication.JwtAuthenticationConverter;
import org.springframework.security.web.SecurityFilterChain;
import org.springframework.security.web.csrf.CookieCsrfTokenRepository;
import org.springframework.security.web.csrf.CsrfException;
import tools.jackson.databind.ObjectMapper;

@Configuration(proxyBeanMethods = false)
@EnableMethodSecurity
public class SecurityConfig {
  @Bean
  PasswordEncoder passwordEncoder() {
    return new BCryptPasswordEncoder();
  }

  @Bean
  SecretKey jwtKey(SecurityProperties properties) {
    try {
      byte[] bytes = Base64.getDecoder().decode(properties.jwtSecretBase64());
      if (bytes.length < 32) throw new IllegalArgumentException();
      if (properties.tokenTtl().isNegative()
          || properties.tokenTtl().isZero()
          || properties.tokenTtl().toHours() > 24) throw new IllegalArgumentException();
      return new SecretKeySpec(bytes, "HmacSHA256");
    } catch (Exception ex) {
      throw new IllegalStateException(
          "JWT_SECRET_BASE64 must contain at least 32 random bytes; check token TTL");
    }
  }

  @Bean
  JwtEncoder jwtEncoder(SecretKey key) {
    return new NimbusJwtEncoder(new ImmutableSecret<>(key));
  }

  @Bean
  JwtDecoder jwtDecoder(SecretKey key, SecurityProperties properties) {
    var decoder = NimbusJwtDecoder.withSecretKey(key).macAlgorithm(MacAlgorithm.HS256).build();
    OAuth2TokenValidator<Jwt> identity =
        jwt -> {
          try {
            UUID.fromString(jwt.getSubject());
            if (!List.of("USER", "ADMIN").contains(jwt.getClaimAsString("role"))
                || !jwt.getAudience().contains(properties.audience())
                || jwt.getExpiresAt() == null) throw new IllegalArgumentException();
            return OAuth2TokenValidatorResult.success();
          } catch (Exception ex) {
            return OAuth2TokenValidatorResult.failure(new OAuth2Error("invalid_token"));
          }
        };
    decoder.setJwtValidator(
        new DelegatingOAuth2TokenValidator<>(
            JwtValidators.createDefaultWithIssuer(properties.issuer()), identity));
    return decoder;
  }

  @Bean
  CookieCsrfTokenRepository csrfRepository(SecurityProperties properties) {
    var repository = new CookieCsrfTokenRepository();
    repository.setCookieName("EVENT_CSRF");
    repository.setCookiePath("/api");
    repository.setCookieCustomizer(
        cookie -> cookie.httpOnly(true).secure(properties.cookieSecure()).sameSite("Lax"));
    return repository;
  }

  @Bean
  SecurityFilterChain securityFilterChain(
      HttpSecurity http,
      CookieTokenResolver resolver,
      CookieCsrfTokenRepository csrf,
      JwtDecoder decoder,
      ObjectMapper mapper)
      throws Exception {
    var converter = new JwtAuthenticationConverter();
    converter.setJwtGrantedAuthoritiesConverter(
        jwt -> List.of(new SimpleGrantedAuthority("ROLE_" + jwt.getClaimAsString("role"))));
    var provider =
        new org.springframework.security.oauth2.server.resource.authentication
            .JwtAuthenticationProvider(decoder);
    provider.setJwtAuthenticationConverter(converter);
    var bearer =
        new org.springframework.security.oauth2.server.resource.web.authentication
            .BearerTokenAuthenticationFilter(
            new org.springframework.security.authentication.ProviderManager(provider));
    bearer.setBearerTokenResolver(resolver);
    bearer.setAuthenticationEntryPoint(
        (request, response, ex) -> write(response, mapper, CommonErrorCode.UNAUTHENTICATED));
    // Cookie JWTs require CSRF on every unsafe request. The Resource Server DSL's
    // default Bearer exemptions/session strategy are intended for header tokens.
    http.addFilterBefore(
        bearer,
        org.springframework.security.web.authentication.UsernamePasswordAuthenticationFilter.class);
    http.formLogin(AbstractHttpConfigurer::disable)
        .httpBasic(AbstractHttpConfigurer::disable)
        .logout(AbstractHttpConfigurer::disable)
        .sessionManagement(
            session -> session.sessionCreationPolicy(SessionCreationPolicy.STATELESS))
        .requestCache(AbstractHttpConfigurer::disable)
        .csrf(
            config ->
                config
                    .csrfTokenRepository(csrf)
                    // JWT verification on each request is not a new login session.
                    // AuthController explicitly rotates CSRF on actual login/logout.
                    .sessionAuthenticationStrategy(
                        new org.springframework.security.web.authentication.session
                            .NullAuthenticatedSessionStrategy()))
        .authorizeHttpRequests(
            auth ->
                auth.requestMatchers(
                        HttpMethod.GET,
                        "/api/events",
                        "/api/events/**",
                        "/api/auth/csrf",
                        "/actuator/health",
                        "/actuator/health/**")
                    .permitAll()
                    .requestMatchers(
                        HttpMethod.POST, "/api/auth/signup", "/api/auth/login", "/api/auth/logout")
                    .permitAll()
                    .requestMatchers(
                        "/api/admin/**",
                        "/actuator/metrics",
                        "/actuator/metrics/**",
                        "/actuator/info")
                    .hasRole("ADMIN")
                    .anyRequest()
                    .authenticated())
        .exceptionHandling(
            errors ->
                errors
                    .authenticationEntryPoint(
                        (request, response, ex) ->
                            write(response, mapper, CommonErrorCode.UNAUTHENTICATED))
                    .accessDeniedHandler(
                        (request, response, ex) ->
                            write(
                                response,
                                mapper,
                                ex instanceof CsrfException
                                    ? CommonErrorCode.INVALID_CSRF_TOKEN
                                    : CommonErrorCode.FORBIDDEN)));
    return http.build();
  }

  private static void write(
      jakarta.servlet.http.HttpServletResponse response, ObjectMapper mapper, CommonErrorCode code)
      throws java.io.IOException {
    response.setStatus(code.status().value());
    response.setContentType(MediaType.APPLICATION_JSON_VALUE);
    response.setCharacterEncoding("UTF-8");
    mapper.writeValue(response.getOutputStream(), ApiResponse.error(code));
  }
}
