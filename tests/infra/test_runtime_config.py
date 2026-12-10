"""Security/compatibility contracts for deployment configuration; no AWS or Docker."""

import base64
import importlib.util
from pathlib import Path
import unittest


ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("render_runtime", ROOT / "scripts/deploy/render_runtime.py")
runtime = importlib.util.module_from_spec(spec)
spec.loader.exec_module(runtime)


class RuntimeConfigTest(unittest.TestCase):
    def setUp(self):
        self.config = {"db_host": "example.ap-northeast-2.rds.amazonaws.com", "db_name": "event_platform",
                       "cache_enabled": False, "redis_host": "localhost", "cookie_secure": True,
                       "db_pool_size": 10, "region": "ap-northeast-2", "log_groups": {"app": "/event-platform/test/app"}}
        self.secret = {"DB_USERNAME": "event_app", "DB_PASSWORD": "synthetic-$'\"#-password",
                       "JWT_SECRET_BASE64": base64.b64encode(b"synthetic-test-key-for-static-validation-only").decode()}
        self.release = {"revision": "a" * 40, "backend_image": "ghcr.io/example/backend@sha256:" + "a" * 64,
                        "frontend_image": "ghcr.io/example/frontend@sha256:" + "b" * 64}

    def render(self):
        return runtime.render(self.config, self.secret, self.release, "i-0123456789abcdef0", "/opt/release")

    def test_raw_env_preserves_password_punctuation_and_keeps_compose_nonsecret(self):
        backend, compose = self.render()
        self.assertIn("DB_PASSWORD=" + self.secret["DB_PASSWORD"] + "\n", backend)
        self.assertNotIn(self.secret["DB_PASSWORD"], compose)
        self.assertIn("sslmode=verify-full", backend)
        self.assertIn("COOKIE_SECURE=true", backend)
        self.assertIn("SEED_ENABLED=false", backend)

    def test_newline_secret_cannot_inject_another_environment_setting(self):
        self.secret["DB_PASSWORD"] = "synthetic-password\nSEED_ENABLED=true"
        with self.assertRaises(ValueError):
            self.render()

    def test_master_role_is_rejected(self):
        self.secret["DB_USERNAME"] = "event_admin"
        with self.assertRaises(ValueError):
            self.render()

    def test_unpinned_image_is_rejected(self):
        self.release["backend_image"] = "ghcr.io/example/backend:latest"
        with self.assertRaises(ValueError):
            self.render()

    def test_jdbc_host_cannot_disable_certificate_verification(self):
        self.config["db_host"] += "/event_platform?sslmode=disable&"
        with self.assertRaises(ValueError):
            self.render()

    def test_weak_jwt_key_is_rejected(self):
        self.secret["JWT_SECRET_BASE64"] = base64.b64encode(b"short").decode()
        with self.assertRaises(ValueError):
            self.render()

    def test_enabled_cache_requires_valid_matching_schema(self):
        self.config.update(cache_enabled=True, redis_host="master.example.cache.amazonaws.com")
        self.secret["REDIS_PASSWORD"] = "synthetic-cache-password"
        backend, _ = self.render()
        self.assertIn("CACHE_ENABLED=true", backend)
        self.assertIn("REDIS_SSL_ENABLED=true", backend)
        self.secret["REDIS_PASSWORD"] = "short"
        with self.assertRaises(ValueError):
            self.render()


if __name__ == "__main__":
    unittest.main()
