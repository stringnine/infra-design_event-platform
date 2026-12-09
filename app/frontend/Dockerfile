FROM node:24.23.0-alpine AS build
WORKDIR /workspace
RUN npm install --global pnpm@10.34.9 --no-audit --no-fund
COPY app/frontend/package.json app/frontend/pnpm-lock.yaml app/frontend/.npmrc ./
RUN pnpm install --frozen-lockfile
COPY app/frontend/ ./
RUN pnpm build

FROM nginx:1.30.8-alpine
COPY config/nginx/frontend.conf /etc/nginx/nginx.conf
COPY --from=build /workspace/dist /usr/share/nginx/html
USER nginx
EXPOSE 8080
HEALTHCHECK --interval=15s --timeout=3s --start-period=10s --retries=3 \
    CMD wget -q -O - http://127.0.0.1:8080/healthz || exit 1
ENTRYPOINT ["nginx", "-g", "daemon off;"]
