import os
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

BACKEND_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_DIR))

from app.config import settings as settings_mod
from app.db.database import get_connection, init_db
from app.db.repository import (
    create_payment,
    get_payment,
    get_subscription_plan,
    get_subscription,
    get_subscription_renewals,
    record_payment_result,
    utc_now_iso,
)


class _PaymentTestMixin:
    def setUp(self) -> None:
        self._tmpdir = tempfile.TemporaryDirectory()
        self._db_file = Path(self._tmpdir.name) / "payments.db"
        self._orig_db_path = os.environ.get("DB_PATH")
        os.environ["DB_PATH"] = str(self._db_file)
        settings_mod.get_settings.cache_clear()
        init_db()
        # Explicitly seed customer identities used by payment test cases.
        for customer_id in (
            "demo-user", "test-user", "success-user", "renew-user",
            "failed-user", "pending-user", "cancelled-user",
        ):
            now = utc_now_iso()
            with get_connection() as conn:
                conn.execute(
                    "INSERT OR IGNORE INTO customers (id, created_at, updated_at) VALUES (?, ?, ?)",
                    (customer_id, now, now),
                )

    def _override_auth(self, app, customer_id: str) -> None:
        from app.auth.dependencies import get_current_user
        app.dependency_overrides[get_current_user] = lambda: {
            "id": f"test-account-{customer_id}",
            "username": f"test-{customer_id}",
            "email": f"test-{customer_id}@example.test",
            "customer_id": customer_id,
            "is_active": 1,
        }
        self.addCleanup(app.dependency_overrides.pop, get_current_user, None)

    def tearDown(self) -> None:
        if self._orig_db_path is None:
            os.environ.pop("DB_PATH", None)
        else:
            os.environ["DB_PATH"] = self._orig_db_path
        settings_mod.get_settings.cache_clear()
        self._tmpdir.cleanup()


def _settings(demo: bool = False, configured: bool = True) -> SimpleNamespace:
    return SimpleNamespace(
        paytm_mid="TESTMID" if configured else "",
        paytm_merchant_key="1234567890123456" if configured else "",
        paytm_environment="staging",
        paytm_base_url="https://securegw-stage.paytm.in",
        paytm_website="WEBSTAGING",
        paytm_demo_mode=demo,
        paytm_callback_url="http://127.0.0.1:8000/api/payments/paytm/callback",
        frontend_url="http://localhost:5173",
    )


def _success_status(order_id: str, amount: str = "99.00") -> dict:
    return {
        "orderId": order_id,
        "mid": "TESTMID",
        "txnAmount": amount,
        "txnId": "PAYTM-TXN-1",
        "resultInfo": {"resultStatus": "TXN_SUCCESS"},
    }


class TestPaytmPayments(_PaymentTestMixin, unittest.TestCase):
    def test_server_trusted_plan_amounts(self) -> None:
        self.assertEqual(get_subscription_plan("starter")["amount"], "99.00")
        self.assertEqual(get_subscription_plan("growth")["amount"], "299.00")
        self.assertEqual(get_subscription_plan("retail_pro")["amount"], "599.00")

    def test_demo_checkout_and_invalid_plan(self) -> None:
        from fastapi.testclient import TestClient
        from app.main import app
        self._override_auth(app, "demo-user")

        with patch(
            "app.routers.payments.get_settings",
            return_value=_settings(demo=True, configured=False),
        ):
            with TestClient(app) as client:
                demo = client.post(
                    "/api/payments/paytm/initiate",
                    json={"plan_id": "starter"},
                )
                invalid = client.post(
                    "/api/payments/paytm/initiate",
                    json={"plan_id": "invalid"},
                )

        self.assertEqual(demo.status_code, 200)
        self.assertTrue(demo.json()["demo"])
        self.assertEqual(invalid.status_code, 422)

    def test_staging_checkout_uses_trusted_amount_and_persists_attempt(self) -> None:
        from fastapi.testclient import TestClient
        from app.main import app
        self._override_auth(app, "test-user")

        response = MagicMock()
        response.raise_for_status.return_value = None
        response.json.return_value = {"body": {"txnToken": "TEST-TOKEN"}}

        with (
            patch("app.routers.payments.get_settings", return_value=_settings()),
            patch("app.routers.payments.paytmchecksum.generateSignature", return_value="SIG"),
            patch("app.routers.payments.httpx.post", return_value=response) as post,
        ):
            with TestClient(app) as client:
                result = client.post(
                    "/api/payments/paytm/initiate",
                    json={"plan_id": "starter"},
                )

        self.assertEqual(result.status_code, 200)
        body = post.call_args.kwargs["json"]["body"]
        self.assertEqual(body["txnAmount"]["value"], "99.00")
        self.assertEqual(body["mid"], "TESTMID")
        self.assertEqual(
            post.call_args.args[0],
            "https://securegw-stage.paytm.in/theia/api/v1/initiateTransaction",
        )
        payment = get_payment(result.json()["order_id"])
        self.assertIsNotNone(payment)
        self.assertEqual(payment["amount"], "99.00")
        self.assertEqual(payment["status"], "INITIATED")
        self.assertEqual(payment["customer_id"], "test-user")

    def test_invalid_callback_checksum_does_not_activate(self) -> None:
        from fastapi.testclient import TestClient
        from app.main import app

        order_id = "OPPTRIX-starter-test-123"
        create_payment(order_id, "test-user", "starter", "99.00")

        with (
            patch("app.routers.payments.get_settings", return_value=_settings()),
            patch("app.routers.payments.paytmchecksum.verifySignature", return_value=False),
        ):
            with TestClient(app) as client:
                response = client.post(
                    "/api/payments/paytm/callback",
                    data={
                        "ORDERID": order_id,
                        "MID": "TESTMID",
                        "TXNAMOUNT": "99.00",
                        "STATUS": "TXN_SUCCESS",
                        "TXNID": "TXN-1",
                        "CHECKSUMHASH": "BAD",
                    },
                    follow_redirects=False,
                )

        self.assertEqual(response.status_code, 303)
        self.assertIn("payment=failed", response.headers["location"])
        self.assertIsNone(get_subscription("test-user"))

    def test_failed_and_pending_callbacks_do_not_activate(self) -> None:
        from fastapi.testclient import TestClient
        from app.main import app

        cases = [
            ("failed", "TXN_FAILURE"),
            ("pending", "PENDING"),
            ("cancelled", "TXN_CANCELLED"),
        ]
        for name, result_status in cases:
            order_id = f"OPPTRIX-starter-{name}-123"
            create_payment(order_id, f"{name}-user", "starter", "99.00")
            status_body = _success_status(order_id)
            status_body["resultInfo"]["resultStatus"] = result_status

            with (
                patch("app.routers.payments.get_settings", return_value=_settings()),
                patch("app.routers.payments.paytmchecksum.verifySignature", return_value=True),
                patch(
                    "app.routers.payments._get_paytm_transaction_status",
                    return_value=status_body,
                ),
            ):
                with TestClient(app) as client:
                    response = client.post(
                        "/api/payments/paytm/callback",
                        data={
                            "ORDERID": order_id,
                            "MID": "TESTMID",
                            "TXNAMOUNT": "99.00",
                            "STATUS": result_status,
                            "TXNID": "TXN-1",
                            "CHECKSUMHASH": "VALID",
                        },
                        follow_redirects=False,
                    )

            self.assertEqual(response.status_code, 303)
            self.assertIn(f"payment={name}", response.headers["location"])
            self.assertIsNone(get_subscription(f"{name}-user"))

    def test_success_callback_activates_once_and_duplicate_does_not_extend(self) -> None:
        from fastapi.testclient import TestClient
        from app.main import app
        self._override_auth(app, "success-user")

        order_id = "OPPTRIX-starter-success-123"
        create_payment(order_id, "success-user", "starter", "99.00")
        status_body = _success_status(order_id)

        with (
            patch("app.routers.payments.get_settings", return_value=_settings()),
            patch("app.routers.payments.paytmchecksum.verifySignature", return_value=True),
            patch(
                "app.routers.payments._get_paytm_transaction_status",
                return_value=status_body,
            ),
        ):
            with TestClient(app) as client:
                first = client.post(
                    "/api/payments/paytm/callback",
                    data={
                        "ORDERID": order_id,
                        "MID": "TESTMID",
                        "TXNAMOUNT": "99.00",
                        "STATUS": "TXN_SUCCESS",
                        "TXNID": "TXN-1",
                        "CHECKSUMHASH": "VALID",
                    },
                    follow_redirects=False,
                )
                subscription_after_first = get_subscription("success-user")
                second = client.post(
                    "/api/payments/paytm/callback",
                    data={
                        "ORDERID": order_id,
                        "MID": "TESTMID",
                        "TXNAMOUNT": "99.00",
                        "STATUS": "TXN_SUCCESS",
                        "TXNID": "TXN-1",
                        "CHECKSUMHASH": "VALID",
                    },
                    follow_redirects=False,
                )
                details = client.get(
                    "/api/payments/paytm/subscription",
                )

        self.assertEqual(first.status_code, 303)
        self.assertEqual(second.status_code, 303)
        self.assertIn("payment=success", first.headers["location"])
        subscription = get_subscription("success-user")
        self.assertIsNotNone(subscription)
        self.assertEqual(subscription["status"], "active")
        self.assertEqual(subscription["expires_at"], subscription_after_first["expires_at"])
        self.assertEqual(len(get_subscription_renewals("success-user")), 1)
        self.assertEqual(details.status_code, 200)
        self.assertTrue(details.json()["active"])
        self.assertEqual(details.json()["plan_id"], "starter")
        self.assertEqual(len(details.json()["renewal_history"]), 1)

    def test_manual_renewal_extends_expiry_and_records_history(self) -> None:
        create_payment("OPPTRIX-starter-first-123", "renew-user", "starter", "99.00")
        record_payment_result("OPPTRIX-starter-first-123", "SUCCESS", "TXN-1")
        first = get_subscription("renew-user")

        create_payment("OPPTRIX-starter-renew-123", "renew-user", "starter", "99.00")
        record_payment_result("OPPTRIX-starter-renew-123", "SUCCESS", "TXN-2")
        renewed = get_subscription("renew-user")

        self.assertIsNotNone(first)
        self.assertIsNotNone(renewed)
        self.assertGreater(renewed["expires_at"], first["expires_at"])
        history = get_subscription_renewals("renew-user")
        self.assertEqual(len(history), 2)
        self.assertEqual(history[0]["renewal_type"], "renewal")


if __name__ == "__main__":
    unittest.main()
