import json
import logging
import uuid
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation

import httpx
import paytmchecksum
from fastapi import APIRouter, Depends, HTTPException, Request

from app.auth.dependencies import get_current_user
from fastapi.responses import RedirectResponse

from app.config.settings import get_settings
from app.db.repository import (
    create_payment,
    get_payment,
    get_subscription,
    get_subscription_plan,
    get_subscription_renewals,
    record_payment_result,
)
from app.schemas.models import (
    PaytmCheckoutRequest,
    PaytmCheckoutResponse,
    SubscriptionDetailsResponse,
)


logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/payments/paytm", tags=["payments"])

PLAN_CONFIG = {
    "starter": ("Starter", Decimal("99.00")),
    "growth": ("Growth", Decimal("299.00")),
    "retail_pro": ("Retail Pro", Decimal("599.00")),
}
PLAN_ALIASES = {
    "professional": "growth",
    "business": "retail_pro",
}


def normalize_plan_id(plan_id: str) -> str:
    return PLAN_ALIASES.get(plan_id, plan_id)


def _amount_matches(actual: str, expected: Decimal) -> bool:
    try:
        return Decimal(actual) == expected
    except (InvalidOperation, TypeError):
        return False


def _map_paytm_status(status: str) -> str:
    normalized = status.upper()
    if normalized in {"TXN_SUCCESS", "SUCCESS"}:
        return "success"
    if normalized in {"PENDING", "TXN_PENDING", "PENDING_TRANSACTION"}:
        return "pending"
    if normalized in {"TXN_CANCELLED", "CANCELLED", "CANCEL"}:
        return "cancelled"
    return "failed"


def _verify_status_response(settings: object, response: dict) -> dict:
    body = response.get("body")
    signature = response.get("head", {}).get("signature")
    if not isinstance(body, dict) or not isinstance(signature, str) or not signature:
        raise ValueError("Paytm status response is missing a signed body.")
    serialized_body = json.dumps(body, separators=(",", ":"), ensure_ascii=False)
    if not paytmchecksum.verifySignature(
        serialized_body,
        settings.paytm_merchant_key,
        signature,
    ):
        raise ValueError("Paytm status response checksum verification failed.")
    return body


def _get_paytm_transaction_status(settings: object, order_id: str) -> dict:
    body = {"mid": settings.paytm_mid, "orderId": order_id}
    signature = paytmchecksum.generateSignature(
        json.dumps(body, separators=(",", ":"), ensure_ascii=False),
        settings.paytm_merchant_key,
    )
    response = httpx.post(
        f"{settings.paytm_base_url}/merchant-status/getTxnStatus",
        json={"body": body, "head": {"signature": signature}},
        timeout=15,
    )
    response.raise_for_status()
    return _verify_status_response(settings, response.json())


@router.post("/initiate", response_model=PaytmCheckoutResponse)
def initiate_paytm_checkout(
    req: PaytmCheckoutRequest,
    current_user: dict = Depends(get_current_user),
) -> PaytmCheckoutResponse:
    settings = get_settings()
    if not settings.paytm_mid.strip() or not settings.paytm_merchant_key.strip():
        if settings.paytm_demo_mode:
            return PaytmCheckoutResponse(
                payment_url="",
                params={},
                demo=True,
            )
        raise HTTPException(
            status_code=503,
            detail="Paytm is not configured. Add PAYTM_MID and PAYTM_MERCHANT_KEY to backend/.env.",
        )

    customer_id = current_user.get("customer_id")
    if not customer_id:
        raise HTTPException(status_code=401, detail="Authenticated customer account is unavailable.")

    plan_id = normalize_plan_id(req.plan_id)
    plan = get_subscription_plan(plan_id)
    if not plan:
        raise HTTPException(status_code=503, detail="The selected subscription plan is unavailable.")
    amount = Decimal(plan["amount"])
    order_id = (
        f"OPPTRIX-{plan_id}-{datetime.now(timezone.utc).strftime('%Y%m%d%H%M%S')}"
        f"-{uuid.uuid4().hex[:8]}"
    )
    request_body = {
        "requestType": "Payment",
        "mid": settings.paytm_mid,
        "websiteName": settings.paytm_website,
        "orderId": order_id,
        "txnAmount": {"value": f"{amount:.2f}", "currency": "INR"},
        "callbackUrl": settings.paytm_callback_url,
        "userInfo": {"custId": str(customer_id)},
    }
    paytm_params = {
        "body": request_body,
        "head": {"clientId": "CIB"},
    }
    paytm_params["head"]["signature"] = paytmchecksum.generateSignature(
        json.dumps(request_body, separators=(",", ":")),
        settings.paytm_merchant_key,
    )

    create_payment(
        order_id=order_id,
        customer_id=customer_id,
        plan_id=plan_id,
        amount=f"{amount:.2f}",
    )

    try:
        response = httpx.post(
            f"{settings.paytm_base_url}/theia/api/v1/initiateTransaction",
            json=paytm_params,
            timeout=15,
        )
        response.raise_for_status()
        data = response.json()
    except Exception as exc:
        logger.error("Paytm transaction initiation failed: %s", exc)
        raise HTTPException(
            status_code=502,
            detail="Paytm could not initiate this checkout.",
        ) from exc

    txn_token = data.get("body", {}).get("txnToken")
    if not txn_token:
        logger.error("Paytm response did not contain txnToken: %s", data)
        raise HTTPException(status_code=502, detail="Paytm did not return a transaction token.")

    return PaytmCheckoutResponse(
        payment_url=f"{settings.paytm_base_url}/theia/processTransaction",
        params={
            "MID": settings.paytm_mid,
            "ORDER_ID": order_id,
            "TXN_TOKEN": txn_token,
            "TXN_AMOUNT": f"{amount:.2f}",
            "CALLBACK_URL": settings.paytm_callback_url,
        },
        order_id=order_id,
    )


@router.post("/callback")
async def paytm_callback(request: Request) -> RedirectResponse:
    settings = get_settings()
    form = await request.form()
    response = {key: str(value) for key, value in form.items()}
    checksum = response.pop("CHECKSUMHASH", "")
    order_id = response.get("ORDERID", "")
    payment = get_payment(order_id)
    if not payment:
        status = "failed"
        return RedirectResponse(
            url=f"{settings.frontend_url.rstrip('/')}/subscriptions?payment={status}&order_id={order_id}",
            status_code=303,
        )

    try:
        verified = bool(checksum) and paytmchecksum.verifySignature(
            response,
            settings.paytm_merchant_key,
            checksum,
        )
        if not verified:
            raise ValueError("Callback checksum verification failed.")

        parts = order_id.split("-")
        if len(parts) < 4 or parts[0] != "OPPTRIX":
            raise ValueError("Invalid Paytm order ID.")
        plan_id = normalize_plan_id(parts[1])
        if plan_id != payment["plan_id"]:
            raise ValueError("Invalid plan in Paytm order ID.")
        if response.get("MID") != settings.paytm_mid:
            raise ValueError("Callback MID mismatch.")
        if not _amount_matches(response.get("TXNAMOUNT", ""), Decimal(payment["amount"])):
            raise ValueError("Callback amount mismatch.")
    except Exception as exc:
        logger.warning("Paytm callback rejected: %s", exc)
        status = "failed"
        return RedirectResponse(
            url=f"{settings.frontend_url.rstrip('/')}/subscriptions?payment={status}&order_id={order_id}",
            status_code=303,
        )

    try:
        status_body = _get_paytm_transaction_status(settings, order_id)
        result_info = status_body.get("resultInfo", {})
        server_status = result_info.get("resultStatus") or status_body.get("STATUS", "")
        if status_body.get("orderId") != order_id or status_body.get("mid") != settings.paytm_mid:
            raise ValueError("Paytm status response identity mismatch.")
        if not _amount_matches(
            str(status_body.get("txnAmount", "")),
            Decimal(payment["amount"]),
        ):
            raise ValueError("Paytm status amount mismatch.")
        status = _map_paytm_status(server_status)
        paytm_txn_id = str(status_body.get("txnId") or response.get("TXNID") or "")
        record_payment_result(order_id, status.upper(), paytm_txn_id)
    except Exception as exc:
        logger.warning("Paytm status verification unavailable: %s", exc)
        status = "pending"
        record_payment_result(order_id, "PENDING")

    return RedirectResponse(
        url=f"{settings.frontend_url.rstrip('/')}/subscriptions?payment={status}&order_id={order_id}",
        status_code=303,
    )


@router.get("/subscription", response_model=SubscriptionDetailsResponse)
def get_subscription_details(
    current_user: dict = Depends(get_current_user),
) -> SubscriptionDetailsResponse:
    customer_id = current_user.get("customer_id")
    if not customer_id:
        raise HTTPException(status_code=401, detail="Authenticated customer account is unavailable.")
    subscription = get_subscription(customer_id)
    renewals = get_subscription_renewals(customer_id)
    if not subscription:
        return SubscriptionDetailsResponse(active=False)
    return SubscriptionDetailsResponse(
        active=subscription["status"] == "active",
        plan_id=subscription["plan_id"],
        status=subscription["status"],
        started_at=subscription["started_at"],
        expires_at=subscription["expires_at"],
        last_payment_order_id=subscription["last_payment_order_id"],
        renewal_history=renewals,
    )
