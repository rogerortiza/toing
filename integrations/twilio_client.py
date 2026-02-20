import logging
from dataclasses import dataclass
from typing import Optional
import uuid

from django.conf import settings

from integrations.models import WhatsAppMessage

try:
    from twilio.rest import Client
except Exception:  # pragma: no cover
    Client = None  # type: ignore


logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class TwilioConfig:
    account_sid: str
    auth_token: str
    enabled: bool = False


def get_twilio_config() -> TwilioConfig:
    """Load Twilio configuration from Django settings/env.

    Expected settings:
      - TWILIO_ACCOUNT_SID
      - TWILIO_AUTH_TOKEN
      - ENABLE_WHATSAPP_OUTBOUND ("1"/"0")
    """

    account_sid = getattr(settings, "TWILIO_ACCOUNT_SID", "") or ""
    auth_token = getattr(settings, "TWILIO_AUTH_TOKEN", "") or ""

    enabled_raw = getattr(settings, "ENABLE_WHATSAPP_OUTBOUND", "0")
    enabled = str(enabled_raw) in {"1", "true", "True", "yes", "YES"}

    return TwilioConfig(account_sid=account_sid, auth_token=auth_token, enabled=enabled)


def _get_client(cfg: TwilioConfig):
    if Client is None:
        raise RuntimeError("twilio library is not installed")
    if not cfg.account_sid or not cfg.auth_token:
        raise RuntimeError("Twilio credentials are not configured")
    return Client(cfg.account_sid, cfg.auth_token)


def send_whatsapp_message(
    *,
    to_e164: str,
    body: str,
    from_e164: Optional[str] = None,
    business_id: Optional[int] = None,
    customer_id: Optional[int] = None,
    appointment_id: Optional[int] = None,
) -> Optional[str]:
    """Send an outbound WhatsApp message via Twilio.

    Args:
      to_e164: recipient phone in E.164 (e.g. +521234567890)
      body: message text
      from_e164: Twilio WhatsApp-enabled number in E.164. If not provided,
                 uses TWILIO_WHATSAPP_FROM_E164 setting.

    Returns:
      Twilio Message SID on success, or None when outbound is disabled.

    Notes:
      - Twilio expects WhatsApp numbers in the form `whatsapp:+<E164>`.
      - If outbound is disabled, we log and return None (safe for dev).
    """

    cfg = get_twilio_config()
    logger.debug(
        "Twilio outbound config: enabled=%s account_sid_set=%s from_override_set=%s",
        cfg.enabled,
        bool(cfg.account_sid),
        bool(from_e164 or getattr(settings, "TWILIO_WHATSAPP_FROM_E164", "")),
    )
    if not cfg.enabled:
        logger.info(
            "Outbound WhatsApp disabled. Set ENABLE_WHATSAPP_OUTBOUND=1 to enable sending."
        )
        return None

    from_e164 = from_e164 or getattr(settings, "TWILIO_WHATSAPP_FROM_E164", "")
    if not from_e164:
        raise RuntimeError("TWILIO_WHATSAPP_FROM_E164 is not configured")

    client = _get_client(cfg)

    to_val = f"whatsapp:{to_e164}"
    from_val = f"whatsapp:{from_e164}"

    # create outbound record (temp sid) so we have an audit trail even if send fails
    temp_sid = f"outbound-temp-{uuid.uuid4().hex}"
    try:
        outbound_msg = WhatsAppMessage.objects.create(
            message_sid=temp_sid,
            provider=WhatsAppMessage.Provider.TWILIO,
            direction=WhatsAppMessage.Direction.OUTBOUND,
            business_id=business_id,
            customer_id=customer_id,
            appointment_id=appointment_id,
            from_e164=from_e164 or "",
            to_e164=to_e164 or "",
            body=body,
            raw_payload={"status": "pending"},
        )
    except Exception:
        outbound_msg = None

    try:
        msg = client.messages.create(
            to=to_val,
            from_=from_val,
            body=body,
        )
        logger.info("Sent WhatsApp message via Twilio. sid=%s to=%s", msg.sid, to_e164)

        if outbound_msg:
            try:
                outbound_msg.message_sid = msg.sid
                outbound_msg.status = "sent"
                outbound_msg.raw_payload = {"sid": msg.sid}
                outbound_msg.save(
                    update_fields=["message_sid", "status", "raw_payload", "updated_at"]
                )
            except Exception:
                logger.exception("Failed updating outbound WhatsAppMessage after send")

        return msg.sid
    except Exception as exc:
        logger.exception("Failed sending WhatsApp message via Twilio to=%s", to_e164)
        if outbound_msg:
            try:
                outbound_msg.status = "failed"
                outbound_msg.raw_payload = {"error": str(exc)}
                outbound_msg.save(update_fields=["status", "raw_payload", "updated_at"])
            except Exception:
                logger.exception(
                    "Failed updating outbound WhatsAppMessage on send failure"
                )
        raise
