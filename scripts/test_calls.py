"""Security and behavior tests for the same-origin outbound-call backend.

Every external service response and request is mocked; these tests never place calls.
"""
import http.client
import json
import os
import sys
import tempfile
import threading
import unittest
import uuid
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parent))
import call_backend as backend
from serve import Handler, safe_public_path


class FakeResponse:
    def __init__(self, value, status=200):
        self.status = status
        self.raw = json.dumps(value).encode("utf-8")

    def read(self, amount=-1):
        return self.raw if amount < 0 else self.raw[:amount]

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return False


class CallBackendTests(unittest.TestCase):
    def setUp(self):
        backend.reset_state_for_tests()
        self.env = patch.dict(os.environ, {
            "MANUS_JWT_SECRET": "fake-test-signing-secret-not-real",
            "MANUS_PROJECT_ID": "fake-project-id",
            "MANUS_OAUTH_API_URL": "https://oauth.test.invalid",
            "MANUS_OAUTH_PORTAL_URL": "https://portal.test.invalid",
            "CALLS_OWNER_EMAIL": "owner@example.test",
            "BOLNA_API_KEY": "fake-bolna-key-not-real",
            "BOLNA_AGENT_ID_COLLECTIONS": "fake-collections-agent-id",
            "BOLNA_AGENT_ID_LEDGER": "fake-ledger-agent-id",
            "BOLNA_AGENT_ID_SUPPLIER": "fake-supplier-agent-id",
        })
        self.env.start()
        self.remote_identity = {"openId": "owner-open-id", "name": "Test Owner", "email": "owner@example.test", "platforms": []}
        self.provider_reply = {"execution_id": str(uuid.uuid4()), "status": "queued"}
        self.provider_status = {"status": "call-disconnected", "conversation_duration": 12.5,
                                "transcript": "do not expose", "recording_url": "https://private.invalid/recording"}
        self.agent_provider = "vobiz"
        self.agent_gets = 0
        self.calls = []
        self.status_requests = 0
        self.exchange_requests = []
        self.network = patch("call_backend.urllib.request.urlopen", side_effect=self.fake_urlopen)
        self.network.start()
        self.addCleanup(self.network.stop)
        self.addCleanup(self.env.stop)
        self.addCleanup(backend.reset_state_for_tests)

    def fake_urlopen(self, request, timeout=0):
        url = request.full_url
        path = urlsplit(url).path
        payload = json.loads(request.data) if request.data else None
        if path.endswith("/GetUserInfoWithJwt"):
            return FakeResponse(dict(self.remote_identity))
        if path.endswith("/ExchangeToken"):
            self.exchange_requests.append((path, payload))
            return FakeResponse({"accessToken": "fake-access-token"})
        if path.endswith("/GetUserInfo"):
            self.exchange_requests.append((path, payload))
            return FakeResponse(dict(self.remote_identity))
        if path.startswith("/v2/agent/"):
            self.agent_gets += 1
            return FakeResponse({"tasks": [{"tools_config": {
                "input": {"provider": self.agent_provider},
                "output": {"provider": self.agent_provider},
            }}]})
        if path == "/call":
            self.calls.append((request, payload))
            reply = dict(self.provider_reply)
            reply["execution_id"] = str(uuid.uuid4())
            return FakeResponse(reply)
        if path.startswith("/executions/"):
            self.status_requests += 1
            return FakeResponse(dict(self.provider_status))
        raise AssertionError("Unexpected external request in test")

    def session_token(self, open_id="owner-open-id", app_id="fake-project-id", exp=None):
        claims = {"appId": app_id, "openId": open_id, "name": "Test Owner",
                  "exp": int(__import__("time").time()) + 3600 if exp is None else exp}
        return backend._sign_jwt(claims)

    def body(self, **overrides):
        result = {"agent": "collections", "recipientPhone": "+14155550123", "fromPhone": "",
                  "consent": True, "requestId": str(uuid.uuid4())}
        result.update(overrides)
        return json.dumps(result).encode("utf-8")

    def authorized_csrf(self, token=None):
        token = token or self.session_token()
        info = backend.session_info(token)
        self.assertTrue(info["authenticated"])
        self.assertTrue(info["authorized"])
        return token, info["csrfToken"]

    def test_no_auth_does_not_contact_provider(self):
        result = backend.session_info(None)
        self.assertFalse(result["authenticated"])
        self.assertFalse(result["authorized"])
        with self.assertRaises(backend.ApiError) as error:
            backend.start_call(None, None, self.body())
        self.assertEqual(error.exception.status, 401)
        self.assertEqual(self.calls, [])

    def test_foreign_app_expired_and_bad_signature_jwts_fail_closed(self):
        foreign = self.session_token(app_id="another-fake-project")
        expired = self.session_token(exp=1)
        good = self.session_token()
        bad_signature = good.rsplit(".", 1)[0] + "." + backend._b64u(b"incorrect-signature")
        for token in (foreign, expired, bad_signature):
            with self.subTest(token="invalid-session"):
                response = backend.session_info(token)
                self.assertFalse(response["authenticated"])
                self.assertNotIn("csrfToken", response)
        self.assertEqual(self.calls, [])

    def test_owner_email_is_checked_case_insensitively_and_foreign_email_is_denied(self):
        self.remote_identity["email"] = "somebody-else@example.test"
        token = self.session_token()
        response = backend.session_info(token)
        self.assertTrue(response["authenticated"])
        self.assertFalse(response["authorized"])
        self.assertNotIn("csrfToken", response)
        with self.assertRaises(backend.ApiError) as error:
            backend.start_call(token, None, self.body())
        self.assertEqual(error.exception.status, 403)
        self.assertEqual(self.calls, [])
        self.remote_identity["email"] = "OWNER@EXAMPLE.TEST"
        backend.reset_state_for_tests()
        self.assertTrue(backend.session_info(token)["authorized"])

    def test_missing_csrf_and_missing_consent_are_rejected(self):
        token, csrf = self.authorized_csrf()
        with self.assertRaises(backend.ApiError) as error:
            backend.start_call(token, None, self.body())
        self.assertEqual(error.exception.status, 403)
        with self.assertRaises(backend.ApiError) as error:
            backend.start_call(token, csrf, self.body(consent=False))
        self.assertEqual(error.exception.status, 400)
        self.assertEqual(self.calls, [])

    def test_invalid_number_unknown_agent_and_extra_fields_are_rejected(self):
        token, csrf = self.authorized_csrf()
        cases = (
            self.body(recipientPhone="4155550123"),
            self.body(fromPhone="not-e164"),
            self.body(agent="arbitrary-agent-id"),
            self.body(agent_id="untrusted-provider-id"),
        )
        for payload in cases:
            with self.subTest(case="invalid-call-body"):
                with self.assertRaises(backend.ApiError) as error:
                    backend.start_call(token, csrf, payload)
                self.assertEqual(error.exception.status, 400)
        self.assertEqual(self.calls, [])

    def test_only_allowlisted_provider_payload_is_sent_and_response_is_minimal(self):
        token, csrf = self.authorized_csrf()
        request_id = str(uuid.uuid4())
        payload = self.body(requestId=request_id, fromPhone="+14155550124",
                            context={"invoice": "INV-123", "amount": 120.5},
                            injectedSecret="must-not-pass")
        with self.assertRaises(backend.ApiError) as error:
            backend.start_call(token, csrf, payload)
        self.assertEqual(error.exception.status, 400)
        self.assertEqual(self.calls, [])
        payload = self.body(requestId=request_id, fromPhone="+14155550124",
                            context={"invoice": "INV-123", "amount": 120.5})
        response = backend.start_call(token, csrf, payload)
        self.assertEqual(response["status"], "queued")
        self.assertEqual(response["agent"], "collections")
        self.assertEqual(set(response), {"executionId", "status", "agent"})
        outgoing_request, outgoing = self.calls[0]
        self.assertEqual(outgoing, {
            "agent_id": "fake-collections-agent-id",
            "recipient_phone_number": "+14155550123",
            "from_phone_number": "+14155550124",
            "user_data": {"invoice": "INV-123", "amount": 120.5},
        })
        self.assertEqual(outgoing_request.get_header("Authorization"), "Bearer fake-bolna-key-not-real")

    def test_vobiz_allows_optional_from_number_but_trunk_requires_it(self):
        token, csrf = self.authorized_csrf()
        # The current verified Vobiz configuration does not require a caller number.
        backend.start_call(token, csrf, self.body())
        self.assertNotIn("from_phone_number", self.calls[0][1])
        self.assertEqual(self.agent_gets, 1)

        backend.reset_state_for_tests()
        token, csrf = self.authorized_csrf(token)
        self.agent_provider = "trunk"
        with self.assertRaises(backend.ApiError) as error:
            backend.start_call(token, csrf, self.body())
        self.assertEqual(error.exception.status, 400)
        self.assertEqual(len(self.calls), 1)
        accepted = backend.start_call(token, csrf, self.body(fromPhone="+14155550124"))
        self.assertEqual(accepted["status"], "queued")
        self.assertEqual(self.calls[-1][1]["from_phone_number"], "+14155550124")

    def test_agent_configuration_lookup_failure_fails_closed_before_call_post(self):
        token, csrf = self.authorized_csrf()
        with patch("call_backend._get_json", side_effect=backend.ProviderFailure("unavailable")):
            with self.assertRaises(backend.ApiError) as error:
                backend.start_call(token, csrf, self.body())
        self.assertEqual(error.exception.status, 503)
        self.assertEqual(self.calls, [])

    def test_request_id_is_idempotent_and_fingerprint_cannot_change(self):
        token, csrf = self.authorized_csrf()
        request_id = str(uuid.uuid4())
        payload = self.body(requestId=request_id)
        first = backend.start_call(token, csrf, payload)
        second = backend.start_call(token, csrf, payload)
        self.assertEqual(first, second)
        self.assertEqual(len(self.calls), 1)
        with self.assertRaises(backend.ApiError) as error:
            backend.start_call(token, csrf, self.body(requestId=request_id, recipientPhone="+14155550124"))
        self.assertEqual(error.exception.status, 409)
        self.assertEqual(len(self.calls), 1)

    def test_uncertain_start_result_is_locked_and_never_automatically_retried(self):
        token, csrf = self.authorized_csrf()
        original = backend._perform_provider_call
        sent = []
        def timeout_after_send(_payload):
            sent.append(True)
            raise backend.ProviderFailure("unknown", uncertain=True)
        with patch.object(backend, "_perform_provider_call", side_effect=timeout_after_send):
            body = self.body()
            with self.assertRaises(backend.ApiError) as error:
                backend.start_call(token, csrf, body)
            self.assertIn("do not retry", error.exception.message)
            with self.assertRaises(backend.ApiError) as replay:
                backend.start_call(token, csrf, body)
            self.assertIn("do not retry", replay.exception.message)
        self.assertEqual(len(sent), 1)
        self.assertIsNotNone(original)

    def test_recipient_cooldown_and_five_per_minute_rate_limit(self):
        token, csrf = self.authorized_csrf()
        first = self.body()
        backend.start_call(token, csrf, first)
        with self.assertRaises(backend.ApiError) as error:
            backend.start_call(token, csrf, self.body())
        self.assertEqual(error.exception.status, 429)
        self.assertEqual(len(self.calls), 1)
        backend.reset_state_for_tests()
        # Re-establish identity after reset, then use five different recipients.
        token, csrf = self.authorized_csrf(token)
        for index in range(5):
            phone = "+1415555" + f"{1000 + index:04d}"
            backend.start_call(token, csrf, self.body(recipientPhone=phone))
        with self.assertRaises(backend.ApiError) as error:
            backend.start_call(token, csrf, self.body(recipientPhone="+14155550999"))
        self.assertEqual(error.exception.status, 429)
        self.assertEqual(len(self.calls), 6)  # one first-call test plus five rate-window calls

    def test_status_is_owner_scoped_allowlisted_and_terminal_cache_expires_later(self):
        token, csrf = self.authorized_csrf()
        started = backend.start_call(token, csrf, self.body())
        status = backend.get_call_status(token, started["executionId"])
        self.assertEqual(status, {"executionId": started["executionId"], "status": "call-disconnected",
                                  "terminal": False, "duration": 12.5})
        self.assertNotIn("recording_url", status)
        self.assertNotIn("transcript", status)
        self.assertEqual(self.status_requests, 1)
        self.provider_status["status"] = "completed"
        cached = backend.get_call_status(token, started["executionId"])
        self.assertEqual(cached["status"], "call-disconnected")
        self.assertEqual(self.status_requests, 1)
        other_owner_same_email = self.session_token(open_id="another-open-id")
        self.remote_identity["openId"] = "another-open-id"
        self.assertTrue(backend.session_info(other_owner_same_email)["authorized"])
        before = self.status_requests
        with self.assertRaises(backend.ApiError) as error:
            backend.get_call_status(other_owner_same_email, started["executionId"])
        self.assertEqual(error.exception.status, 404)
        self.assertEqual(self.status_requests, before)

    def test_oauth_state_is_origin_bound_and_callback_redirect_is_fixed(self):
        # Preview may expose HTTPS to the browser while the internal Host is loopback.
        start = backend.oauth_start("https://shop.example.test", "127.0.0.1:3000", "https://shop.example.test")
        parsed = urlsplit(start["url"])
        query = parse_qs(parsed.query)
        self.assertEqual(parsed.path, "/app-auth")
        self.assertEqual(query["redirectUri"], ["https://shop.example.test/api/oauth/callback"])
        with self.assertRaises(backend.ApiError):
            backend.oauth_start("https://shop.example.test", "127.0.0.1:3000", "https://attacker.example")
        state_value = query["state"][0]
        state = json.loads(backend._unb64u(state_value))
        state["redirectUri"] = "https://attacker.example/steal"
        tampered = backend._b64u(json.dumps(state, separators=(",", ":"), sort_keys=True).encode())
        with self.assertRaises(backend.ApiError):
            backend.oauth_callback("fake-code", tampered, start["stateCookie"])
        self.assertEqual(self.exchange_requests, [])
        token, secure = backend.oauth_callback("fake-code", state_value, start["stateCookie"])
        self.assertTrue(secure)
        claims = backend._verify_session_jwt(token)
        self.assertEqual(claims["appId"], "fake-project-id")
        self.assertEqual(claims["openId"], "owner-open-id")
        self.assertTrue(backend.session_info(token)["authorized"])
        self.assertEqual([item[0].split("/")[-1] for item in self.exchange_requests], ["ExchangeToken", "GetUserInfo"])
        with self.assertRaises(backend.ApiError):
            backend.oauth_callback("fake-code", state_value, start["stateCookie"])
        self.assertEqual(len(self.exchange_requests), 2)

    def test_local_http_oauth_cookie_mode_is_separate(self):
        result = backend.oauth_start("http://localhost:3000", "localhost:3000", "http://localhost:3000")
        self.assertTrue(result["localHttp"])
        self.assertFalse(result["secure"])
        with self.assertRaises(backend.ApiError):
            backend.oauth_start("http://public.example.test", "public.example.test", "http://public.example.test")


class ServerRoutingTests(unittest.TestCase):
    def test_public_path_rejects_traversal_and_symlink_escape(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir) / "public"
            root.mkdir()
            outside = Path(temp_dir) / "private.txt"
            outside.write_text("not public")
            (root / "leak.txt").symlink_to(outside)
            self.assertIsNone(safe_public_path("/%2e%2e/private.txt", root))
            self.assertIsNone(safe_public_path("/leak.txt", root))
            self.assertIsNone(safe_public_path("/..%2fprivate.txt", root))

    def test_api_miss_never_falls_back_to_spa_and_health_is_public(self):
        server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        host, port = str(server.server_address[0]), int(server.server_address[1])
        connection = http.client.HTTPConnection(host, port, timeout=5)
        self.addCleanup(connection.close)
        connection.request("GET", "/api/not-a-route?code=must-not-be-logged")
        response = connection.getresponse()
        data = response.read()
        self.assertEqual(response.status, 404)
        self.assertEqual(json.loads(data), {"error": "Not found."})
        cache_control = response.getheader("Cache-Control")
        self.assertIsNotNone(cache_control)
        self.assertIn("no-store", cache_control or "")
        connection.request("GET", "/health")
        health = connection.getresponse()
        self.assertEqual(health.status, 200)
        self.assertEqual(json.loads(health.read()), {"status": "ok"})
        connection.request("GET", "/settings")
        page = connection.getresponse()
        body = page.read()
        self.assertEqual(page.status, 200)
        self.assertIn(b"<!doctype html", body.lower())
        connection.request("GET", "/scripts/")
        directory = connection.getresponse()
        directory.read()
        self.assertEqual(directory.status, 404)


if __name__ == "__main__":
    unittest.main()
