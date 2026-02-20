from django.urls import path

from .views import twilio_status_callback, twilio_whatsapp_webhook

urlpatterns = [
    path(
        "webhooks/twilio/whatsapp/",
        twilio_whatsapp_webhook,
        name="twilio-whatsapp-webhook",
    ),
    path(
        "webhooks/twilio/status/",
        twilio_status_callback,
        name="twilio-status-callback",
    ),
]
