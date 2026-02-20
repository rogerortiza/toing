from django.db import models


class WhatsAppMessage(models.Model):
    """Stores inbound/outbound WhatsApp messages.

    Primary use-case (now): persist inbound messages coming from Twilio webhooks.
    Future use-case: also persist outbound confirmations/reminders and delivery status.
    """

    class Provider(models.TextChoices):
        TWILIO = "twilio", "Twilio"

    class Direction(models.TextChoices):
        INBOUND = "inbound", "Inbound"
        OUTBOUND = "outbound", "Outbound"

    provider = models.CharField(
        max_length=32,
        choices=Provider.choices,
        default=Provider.TWILIO,
        db_index=True,
    )
    direction = models.CharField(
        max_length=16,
        choices=Direction.choices,
        default=Direction.INBOUND,
        db_index=True,
    )

    # Twilio MessageSid / unique provider message id
    message_sid = models.CharField(max_length=64, unique=True)

    business = models.ForeignKey(
        "accounts.Business",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="whatsapp_messages",
    )
    customer = models.ForeignKey(
        "booking.Customer",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="whatsapp_messages",
    )
    appointment = models.ForeignKey(
        "booking.Appointment",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="whatsapp_messages",
    )

    from_e164 = models.CharField(max_length=32, db_index=True)
    to_e164 = models.CharField(max_length=32, db_index=True)

    body = models.TextField(blank=True, default="")

    # Full incoming payload (or outbound request/response) for audit/debug.
    raw_payload = models.JSONField(default=dict, blank=True)

    # Optional: status for outbound delivery tracking later
    status = models.CharField(max_length=32, blank=True, default="")

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["provider", "direction", "created_at"]),
            models.Index(fields=["from_e164", "created_at"]),
            models.Index(fields=["to_e164", "created_at"]),
        ]

    def __str__(self) -> str:
        return f"{self.provider}:{self.direction}:{self.message_sid}"
