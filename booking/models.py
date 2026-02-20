from datetime import timedelta

from django.conf import settings
from django.db import models
from django.utils import timezone

from core.models import TimeStampedModel


class Customer(TimeStampedModel):
    """End-customer (usually identified by WhatsApp phone). Not a Django auth user in v1."""

    business = models.ForeignKey("accounts.Business", on_delete=models.CASCADE)

    # E.164 phone (e.g. +521XXXXXXXXXX). Unique per business.
    phone_e164 = models.CharField(max_length=32)

    name = models.CharField(max_length=200, blank=True, null=True)
    email = models.EmailField(blank=True, null=True)

    opt_in_whatsapp = models.BooleanField(default=True)

    # Optional: if later you allow customers to create accounts, link here.
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="customer_profile",
    )

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["business", "phone_e164"],
                name="uniq_customer_phone_per_business",
            ),
        ]
        indexes = [
            models.Index(fields=["business", "phone_e164"]),
            models.Index(fields=["business", "name"]),
        ]

    def __str__(self) -> str:
        return f"{self.name or self.phone_e164}"


class Service(TimeStampedModel):
    """A bookable service (e.g. haircut, manicure)."""

    business = models.ForeignKey("accounts.Business", on_delete=models.CASCADE)

    name = models.CharField(max_length=200)
    description = models.TextField(blank=True, null=True)

    duration_minutes = models.PositiveSmallIntegerField(default=30)

    # Buffers help prevent back-to-back scheduling (cleaning, prep time).
    buffer_before_minutes = models.PositiveSmallIntegerField(default=0)
    buffer_after_minutes = models.PositiveSmallIntegerField(default=0)

    # Optional pricing
    price_amount = models.DecimalField(
        max_digits=10, decimal_places=2, blank=True, null=True
    )
    price_currency = models.CharField(max_length=3, blank=True, null=True)

    is_active = models.BooleanField(default=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["business", "name"], name="uniq_service_name_per_business"
            ),
        ]
        indexes = [
            models.Index(fields=["business", "is_active"]),
        ]

    def __str__(self) -> str:
        return self.name


class AvailabilityRule(TimeStampedModel):
    """Weekly recurring availability for a business (v1: single-calendar)."""

    class Weekday(models.IntegerChoices):
        MONDAY = 0, "Monday"
        TUESDAY = 1, "Tuesday"
        WEDNESDAY = 2, "Wednesday"
        THURSDAY = 3, "Thursday"
        FRIDAY = 4, "Friday"
        SATURDAY = 5, "Saturday"
        SUNDAY = 6, "Sunday"

    business = models.ForeignKey("accounts.Business", on_delete=models.CASCADE)

    weekday = models.PositiveSmallIntegerField(choices=Weekday.choices)
    start_time = models.TimeField()
    end_time = models.TimeField()

    is_active = models.BooleanField(default=True)

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=models.Q(end_time__gt=models.F("start_time")),
                name="avail_end_after_start",
            ),
        ]
        indexes = [
            models.Index(fields=["business", "weekday", "is_active"]),
        ]

    def __str__(self) -> str:
        return f"{self.get_weekday_display()} {self.start_time}-{self.end_time}"


class TimeOff(TimeStampedModel):
    """One-off blocks like vacations, lunch breaks, holidays."""

    business = models.ForeignKey("accounts.Business", on_delete=models.CASCADE)

    start_dt = models.DateTimeField()
    end_dt = models.DateTimeField()

    reason = models.CharField(max_length=255, blank=True, null=True)

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=models.Q(end_dt__gt=models.F("start_dt")),
                name="timeoff_end_after_start",
            ),
        ]
        indexes = [
            models.Index(fields=["business", "start_dt"]),
        ]

    def __str__(self) -> str:
        return f"{self.start_dt} - {self.end_dt}"


class Appointment(TimeStampedModel):
    """A scheduled appointment."""

    class Status(models.TextChoices):
        PENDING = "pending", "Pending"  # created but not confirmed (optional)
        BOOKED = "booked", "Booked"
        CANCELLED = "cancelled", "Cancelled"
        COMPLETED = "completed", "Completed"
        NO_SHOW = "no_show", "No-show"

    class Source(models.TextChoices):
        WEB = "web", "Web"
        WHATSAPP = "whatsapp", "WhatsApp"
        ADMIN = "admin", "Admin"
        API = "api", "API"

    business = models.ForeignKey("accounts.Business", on_delete=models.CASCADE)

    service = models.ForeignKey(Service, on_delete=models.PROTECT)
    customer = models.ForeignKey(Customer, on_delete=models.CASCADE)

    start = models.DateTimeField()
    end = models.DateTimeField()

    status = models.CharField(
        max_length=20, choices=Status.choices, default=Status.BOOKED
    )
    source = models.CharField(max_length=20, choices=Source.choices, default=Source.WEB)

    notes = models.TextField(blank=True, null=True)
    cancel_reason = models.CharField(max_length=255, blank=True, null=True)

    # For extra structured info (e.g. provider message ids, LLM intent, etc.)
    metadata = models.JSONField(default=dict, blank=True)

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=models.Q(end__gt=models.F("start")),
                name="appt_end_after_start",
            ),
        ]
        indexes = [
            models.Index(fields=["business", "start"]),
            models.Index(fields=["business", "status", "start"]),
            models.Index(fields=["customer", "start"]),
        ]

    def __str__(self) -> str:
        return f"{self.service} @ {self.start}"

    @property
    def duration_minutes(self) -> int:
        delta: timedelta = self.end - self.start
        return int(delta.total_seconds() // 60)


class SlotReservation(TimeStampedModel):
    """Short-lived hold to avoid race conditions while user confirms a slot."""

    class Status(models.TextChoices):
        HELD = "held", "Held"
        CONSUMED = "consumed", "Consumed"
        EXPIRED = "expired", "Expired"
        CANCELLED = "cancelled", "Cancelled"

    business = models.ForeignKey("accounts.Business", on_delete=models.CASCADE)
    service = models.ForeignKey(Service, on_delete=models.PROTECT)
    customer = models.ForeignKey(Customer, on_delete=models.CASCADE)

    start = models.DateTimeField()
    end = models.DateTimeField()

    status = models.CharField(
        max_length=20, choices=Status.choices, default=Status.HELD
    )

    # Used for idempotency / tracing across channels
    external_id = models.CharField(max_length=128, blank=True, null=True)

    # Default hold window (e.g., 10 minutes)
    def default_expires_at():
        return timezone.now() + timedelta(minutes=10)

    expires_at = models.DateTimeField(default=default_expires_at)

    class Meta:
        indexes = [
            models.Index(fields=["business", "status", "expires_at"]),
            models.Index(fields=["business", "start"]),
        ]

    def __str__(self) -> str:
        return f"Hold({self.business_id}) {self.start}-{self.end} [{self.status}]"

    def is_expired(self) -> bool:
        return timezone.now() >= self.expires_at
