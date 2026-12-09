package com.eventplatform.backend.global.observability;

import jakarta.servlet.FilterChain;
import jakarta.servlet.ServletException;
import jakarta.servlet.http.HttpServletRequest;
import jakarta.servlet.http.HttpServletResponse;
import java.io.IOException;
import java.util.UUID;
import org.slf4j.MDC;
import org.springframework.core.Ordered;
import org.springframework.core.annotation.Order;
import org.springframework.stereotype.Component;
import org.springframework.web.filter.OncePerRequestFilter;

@Component
@Order(Ordered.HIGHEST_PRECEDENCE + 10)
public class InstanceInfoFilter extends OncePerRequestFilter {
  private final String instanceId;
  private final String version;

  public InstanceInfoFilter(org.springframework.core.env.Environment environment) {
    this.instanceId =
        environment.getProperty("app.instance-id", "").isBlank()
            ? UUID.randomUUID().toString().substring(0, 8)
            : environment.getProperty("app.instance-id");
    this.version = environment.getProperty("app.version", "local");
    if (!instanceId.matches("[A-Za-z0-9._-]{1,128}") || !version.matches("[A-Za-z0-9._:-]{1,128}"))
      throw new IllegalStateException("Invalid instance identifier or application version");
  }

  @Override
  protected void doFilterInternal(
      HttpServletRequest request, HttpServletResponse response, FilterChain chain)
      throws ServletException, IOException {
    String requestId = UUID.randomUUID().toString();
    response.setHeader("X-App-Instance", instanceId);
    response.setHeader("X-App-Version", version);
    response.setHeader("X-Request-Id", requestId);
    MDC.put("requestId", requestId);
    try {
      chain.doFilter(request, response);
    } finally {
      MDC.remove("requestId");
    }
  }
}
