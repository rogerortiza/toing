import urllib.parse
from django.core.signing import TimestampSigner, BadSignature, SignatureExpired
from django.shortcuts import get_object_or_404, render
from django.http import HttpResponseBadRequest

from accounts.models import Business
from booking.models import Customer, Service


signer = TimestampSigner()


def booking_view(request, business_slug: str):
    """Public booking page reached from the WhatsApp booking link.

    Expected query param: ?token=<signed token>
    Token payload: "<business_id>:<phone_e164>" signed with TimestampSigner.

    The view verifies the token, resolves business and customer (if exists),
    and renders a simple booking template where the frontend can call
    `/api/v1/slots/` and `/api/v1/appointments/` to finish the flow.

    This keeps the server-side logic small and delegates slot calculation
    and appointment creation to the API endpoints we already implemented.
    """

    token_q = request.GET.get("token")
    if not token_q:
        return HttpResponseBadRequest("Missing token")

    # URL-decoded token
    try:
        token = urllib.parse.unquote(token_q)
    except Exception:
        token = token_q

    # Unsign token (max_age: 24 hours)
    try:
        payload = signer.unsign(token, max_age=60 * 60 * 24)
    except SignatureExpired:
        return HttpResponseBadRequest(
            "Token expired. Por favor solicita otro link por WhatsApp."
        )
    except BadSignature:
        return HttpResponseBadRequest("Token inválido.")

    # Expect payload format: "<business_id>:<phone>"
    try:
        business_id_str, phone = payload.split(":", 1)
        business_id = int(business_id_str)
    except Exception:
        return HttpResponseBadRequest("Token mal formado.")

    business = get_object_or_404(
        Business, pk=business_id, slug=business_slug, is_active=True
    )

    customer = Customer.objects.filter(business=business, phone_e164=phone).first()

    services = Service.objects.filter(business=business, is_active=True).order_by(
        "name"
    )

    context = {
        "business": business,
        "customer_phone": phone,
        "customer": customer,
        "services": services,
        "token": token_q,  # keep encoded token for client-side requests
    }

    # Render a template (frontend will use the context to call API for slots/booking)
    return render(request, "booking/book.html", context)
