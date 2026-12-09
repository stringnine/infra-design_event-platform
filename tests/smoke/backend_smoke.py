"""Local-only packaged-backend smoke check. Credentials are never printed."""
import argparse
import datetime as dt
import http.cookiejar
import json
from pathlib import Path
import secrets
import urllib.error
import urllib.parse
import urllib.request

class Client:
    def __init__(self, base):
        self.base = base.rstrip("/")
        self.opener = urllib.request.build_opener(
            urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
        self.csrf = None

    def request(self, method, path, data=None):
        headers = {"Accept": "application/json"}
        if data is not None:
            headers["Content-Type"] = "application/json"
        if method == "POST" and self.csrf:
            headers[self.csrf["headerName"]] = self.csrf["token"]
        body = None if data is None else json.dumps(data).encode()
        req = urllib.request.Request(self.base + path, body, headers, method=method)
        try:
            with self.opener.open(req, timeout=15) as response:
                raw = response.read()
                return response.status, json.loads(raw) if raw else {}, response.headers
        except urllib.error.HTTPError as error:
            raw = error.read()
            return error.code, json.loads(raw) if raw else {}, error.headers

    def refresh_csrf(self):
        status, body, _ = self.request("GET", "/api/auth/csrf")
        require(status == 200, "CSRF retrieval")
        self.csrf = body["data"]

    def login(self, login_id, password):
        self.refresh_csrf()
        status, _, _ = self.request("POST", "/api/auth/login",
                                   {"loginId": login_id, "password": password})
        require(status == 200, "login")
        self.refresh_csrf()

def require(condition, label):
    if not condition:
        raise RuntimeError("Smoke check failed: " + label)

def iso(value):
    return value.isoformat().replace("+00:00", "Z")

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--base-url", required=True)
    parser.add_argument("--env-file", type=Path, default=Path(".env"))
    args = parser.parse_args()
    target = urllib.parse.urlsplit(args.base_url)
    require(target.scheme == "http" and target.hostname in {"localhost", "127.0.0.1"},
            "target must be the local verification application")
    values = dict(line.split("=", 1) for line in args.env_file.read_text(encoding="utf-8").splitlines()
                  if line and not line.startswith("#") and "=" in line)
    public = Client(args.base_url)
    status, health, headers = public.request("GET", "/actuator/health/liveness")
    require(status == 200 and health["status"] == "UP", "liveness")
    require(bool(headers.get("X-App-Instance")), "instance header")
    status, listing, _ = public.request("GET", "/api/events")
    require(status == 200 and listing["data"]["totalElements"] >= 3, "local seed events")
    member = Client(args.base_url)
    member.refresh_csrf()
    login_id = "smoke_" + secrets.token_hex(6)
    password = secrets.token_urlsafe(24)
    status, _, _ = member.request("POST", "/api/auth/signup",
        {"loginId": login_id, "password": password, "nickname": "가상스모크참가자"})
    require(status == 201, "signup")
    member.login(login_id, password)
    require(member.request("GET", "/api/admin/events")[0] == 403, "USER permission")
    admin = Client(args.base_url)
    admin.login(values.get("ADMIN_LOGIN_ID", "admin"), values["ADMIN_PASSWORD"])
    now = dt.datetime.now(dt.timezone.utc)
    status, event, _ = admin.request("POST", "/api/admin/events", {
        "title": "컨테이너 검증용 가상 행사", "category": "SEMINAR", "organizer": "가상대학교 연합",
        "targetAudience": "전국 대학생", "startsAt": iso(now + dt.timedelta(days=1)),
        "endsAt": iso(now + dt.timedelta(days=1, hours=1)), "venue": "가상대학교 강당",
        "registrationOpensAt": iso(now - dt.timedelta(minutes=1)),
        "registrationClosesAt": iso(now + dt.timedelta(hours=1)), "capacity": 1,
        "description": "패키징 검증 전용 가상 데이터"})
    require(status == 201, "admin event creation")
    event_id = event["data"]["id"]
    path = "/api/events/" + event_id + "/registrations"
    require(member.request("POST", path, {"schoolName": "가상대학교 A"})[0] == 201,
            "registration")
    status, duplicate, _ = member.request("POST", path, {"schoolName": "가상대학교 A"})
    require(status == 409 and duplicate["code"] == "ALREADY_REGISTERED", "duplicate")
    status, available, _ = public.request("GET", "/api/events/" + event_id + "/availability")
    require(status == 200 and available["data"]["remaining"] == 0, "live capacity")
    status, mine, _ = member.request("GET", "/api/registrations/me?eventId=" + event_id)
    require(status == 200 and mine["data"]["totalElements"] == 1, "own registration")
    status, applicants, _ = admin.request("GET", "/api/admin/events/" + event_id + "/registrations")
    require(status == 200 and applicants["data"]["totalElements"] == 1, "admin applicants")
    require(member.request("POST", "/api/auth/logout")[0] == 204, "logout")
    require(member.request("GET", "/api/auth/me")[0] == 401, "logged-out state")
    print(json.dumps({"result": "PASS", "checks": [
        "liveness", "instance-header", "seed", "signup", "login", "permissions",
        "event-create", "register", "duplicate", "availability", "mine", "applicants", "logout"
    ]}, ensure_ascii=False))

if __name__ == "__main__":
    main()
