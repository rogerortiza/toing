import logging
import urllib.parse

from django.conf import settings
from django.core.signing import TimestampSigner
from django.http import HttpResponse, JsonResponse
from django.views.decorators.csrf import csrf_exempt

from twilio.request_validator import RequestValidator

from accounts.models import Business
from booking.models import Customer
from .models import WhatsAppMessage

signer = TimestampSigner()

logger = logging.getLogger(__name__)


def _twilio_validation_url(request) -> str:
    """Return the URL string Twilio expects for signature validation.

    Common pitfall: behind ngrok/proxies Django may see http:// while Twilio signs https://.
    You can override with TWILIO_WEBHOOK_URL in settings/env to match the exact configured URL.
    """

    override = getattr(settings, "TWILIO_WEBHOOK_URL", None)
    if override:
        return override

    # Try to respect proxy headers
    proto = request.META.get("HTTP_X_FORWARDED_PROTO")
    host = request.META.get("HTTP_X_FORWARDED_HOST") or request.get_host()
    if proto and host:
        return f"{proto}://{host}{request.get_full_path()}"

    return request.build_absolute_uri()


# Helper for using a different override URL for signature validation
def _twilio_validation_url_for(request, setting_name: str) -> str:
    """Return the URL Twilio expects for signature validation for a specific webhook.

    Use `setting_name` to optionally override with an exact URL (recommended behind ngrok/proxies).
    """

    override = getattr(settings, setting_name, None)
    if override:
        return override

    # Fall back to the generic builder (respects proxy headers)
    return _twilio_validation_url(request)


def _strip_whatsapp_prefix(value: str | None) -> str | None:
    if not value:
        return value
    v = value.strip()
    if v.startswith("whatsapp:"):
        return v.split(":", 1)[1]
    return v


def _build_booking_link(request, business: Business, phone_e164: str) -> str:
    """Build a booking link for the customer.

    We generate a signed token so the booking UI can identify the customer phone + business.
    Token format (signed): "<business_id>:<phone_e164>".

    IMPORTANT: Your booking UI should verify/unsign this token server-side before using it.
    """

    payload = f"{business.id}:{phone_e164}"
    token = signer.sign(payload)
    token_q = urllib.parse.quote(token, safe="")

    # Prefer an explicit FRONTEND_BASE_URL if set (e.g. https://abcd.ngrok.io)
    base = getattr(settings, "FRONTEND_BASE_URL", None) or request.build_absolute_uri(
        "/"
    ).rstrip("/")

    return f"{base}/b/{business.slug}/book?token={token_q}"


@csrf_exempt
def twilio_whatsapp_webhook(request):
    """Incoming WhatsApp webhook from Twilio.

    - Validates the request signature with TWILIO_AUTH_TOKEN.
    - Resolves Business by the receiving WhatsApp number (Business.whatsapp_phone_e164).
    - Creates/updates a Customer identified by the sender phone.
    - Responds with TwiML containing a booking link (Phase 0 flow).

    Twilio sends form-encoded parameters like:
      From=whatsapp:+521...
      To=whatsapp:+1...
      Body=...
      MessageSid=...
    """

    twilio_auth_token = getattr(settings, "TWILIO_AUTH_TOKEN", None)
    if not twilio_auth_token:
        return JsonResponse(
            {"detail": "TWILIO_AUTH_TOKEN is not configured in settings"},
            status=500,
        )

    validate_sig = getattr(settings, "TWILIO_VALIDATE_SIGNATURE", True)

    # Validate Twilio signature
    params = request.POST.dict() if request.method == "POST" else {}
    signature = request.META.get("HTTP_X_TWILIO_SIGNATURE", "")

    if validate_sig:
        validator = RequestValidator(twilio_auth_token)
        url = _twilio_validation_url(request)
        if not validator.validate(url, params, signature):
            logger.warning(
                "Invalid Twilio signature. url=%s from=%s to=%s",
                url,
                params.get("From"),
                params.get("To"),
            )
            return JsonResponse({"detail": "Invalid Twilio signature"}, status=400)
    else:
        logger.warning(
            "TWILIO_VALIDATE_SIGNATURE=False (debug mode). Skipping signature validation."
        )

    from_number = _strip_whatsapp_prefix(
        params.get("From") or params.get("FromAddress")
    )
    to_number = _strip_whatsapp_prefix(params.get("To"))
    body = (params.get("Body") or "").strip()

    logger.info(
        "Incoming WhatsApp message via Twilio: from=%s to=%s body=%r",
        from_number,
        to_number,
        body,
    )

    # Persist inbound message (idempotent by message_sid; Twilio may retry webhooks)
    message_sid = (
        params.get("MessageSid") or params.get("SmsMessageSid") or params.get("SmsSid")
    )
    if message_sid:
        WhatsAppMessage.objects.get_or_create(
            message_sid=message_sid,
            defaults={
                "provider": WhatsAppMessage.Provider.TWILIO,
                "direction": WhatsAppMessage.Direction.INBOUND,
                "from_e164": from_number or "",
                "to_e164": to_number or "",
                "body": body,
                "raw_payload": params,
            },
        )

    if not from_number or not to_number:
        return JsonResponse({"detail": "Missing From/To in Twilio payload"}, status=400)

    # Resolve business by its WhatsApp number
    business = Business.objects.filter(
        whatsapp_phone_e164=to_number,
        is_active=True,
    ).first()

    if not business:
        # Return 200 to avoid Twilio retries, but include detail for debugging
        return JsonResponse({"detail": "Unknown business number"}, status=200)

    # Create/update customer
    customer, _ = Customer.objects.get_or_create(
        business=business,
        phone_e164=from_number,
        defaults={"name": None, "opt_in_whatsapp": True},
    )

    # Link business/customer to the persisted message (if we have a sid)
    if message_sid:
        WhatsAppMessage.objects.filter(message_sid=message_sid).update(
            business=business,
            customer=customer,
        )

    # Phase 0: Always reply with a booking link (you can branch on `body` later)
    booking_link = _build_booking_link(request, business, from_number)

    # Basic TwiML response
    # NOTE: Keep XML small; Twilio will deliver it to WhatsApp as a message.
    twiml = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        "<Response>"
        "<Message>Hola 👋 Puedes agendar tu cita aquí: "
        f"{booking_link}"
        "</Message>"
        "</Response>"
    )

    return HttpResponse(twiml, content_type="application/xml")


# Twilio Messaging Status Callback webhook
@csrf_exempt
def twilio_status_callback(request):
    """Twilio Messaging Status Callback webhook.

    Twilio can POST delivery events for outbound messages.

    Typical fields:
      - MessageSid (the outbound message SID)
      - MessageStatus (queued, sent, delivered, undelivered, failed, etc.)
      - ErrorCode / ErrorMessage (optional)

    We update `WhatsAppMessage.status` by matching `message_sid`.

    Signature validation:
      - Uses TWILIO_AUTH_TOKEN.
      - Can be disabled via TWILIO_VALIDATE_SIGNATURE=False.
      - Can be overridden with TWILIO_STATUS_WEBHOOK_URL for exact URL matching.
    """

    twilio_auth_token = getattr(settings, "TWILIO_AUTH_TOKEN", None)
    if not twilio_auth_token:
        return JsonResponse(
            {"detail": "TWILIO_AUTH_TOKEN is not configured in settings"},
            status=500,
        )

    validate_sig = getattr(settings, "TWILIO_VALIDATE_SIGNATURE", True)

    params = request.POST.dict() if request.method == "POST" else {}
    signature = request.META.get("HTTP_X_TWILIO_SIGNATURE", "")

    if validate_sig:
        validator = RequestValidator(twilio_auth_token)
        url = _twilio_validation_url_for(request, "TWILIO_STATUS_WEBHOOK_URL")
        if not validator.validate(url, params, signature):
            logger.warning(
                "Invalid Twilio signature (status callback). url=%s sid=%s",
                url,
                params.get("MessageSid"),
            )
            return JsonResponse({"detail": "Invalid Twilio signature"}, status=400)

    message_sid = params.get("MessageSid") or params.get("SmsMessageSid")
    message_status = params.get("MessageStatus") or params.get("SmsStatus")

    if not message_sid or not message_status:
        return JsonResponse({"detail": "Missing MessageSid/MessageStatus"}, status=400)

    # Best-effort update. If we don't find a matching record, still 200 to avoid retries.
    updated = WhatsAppMessage.objects.filter(message_sid=message_sid).update(
        status=str(message_status),
        raw_payload=params,
    )

    if updated:
        logger.info(
            "Updated WhatsAppMessage status. sid=%s status=%s",
            message_sid,
            message_status,
        )
    else:
        logger.info(
            "No WhatsAppMessage found for status callback. sid=%s status=%s",
            message_sid,
            message_status,
        )

    return HttpResponse("OK", content_type="text/plain")
