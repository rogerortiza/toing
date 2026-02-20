from django.conf import settings
from django.db import models

from core.models import TimeStampedModel


class Business(TimeStampedModel):
    """A tenant (one small business)."""

    name = models.CharField(max_length=200)
    slug = models.SlugField(max_length=80, unique=True)

    # Operational defaults
    timezone = models.CharField(max_length=64, default="America/Mexico_City")

    # WhatsApp number for this business in E.164 format, e.g. +521XXXXXXXXXX
    whatsapp_phone_e164 = models.CharField(max_length=32, blank=True, null=True)

    # Optional contact info
    contact_email = models.EmailField(blank=True, null=True)

    is_active = models.BooleanField(default=True)

    class Meta:
        indexes = [
            models.Index(fields=["slug"]),
            models.Index(fields=["whatsapp_phone_e164"]),
        ]

    def __str__(self) -> str:
        return self.name


class BusinessMembership(TimeStampedModel):
    """Assigns a Django user to a Business with a role."""

    ROLE_OWNER = "owner"
    ROLE_STAFF = "staff"
    ROLE_ADMIN = "admin"

    ROLE_CHOICES = [
        (ROLE_OWNER, "Owner"),
        (ROLE_STAFF, "Staff"),
        (ROLE_ADMIN, "Admin"),
    ]

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    business = models.ForeignKey(Business, on_delete=models.CASCADE)

    role = models.CharField(max_length=20, choices=ROLE_CHOICES, default=ROLE_STAFF)
    is_active = models.BooleanField(default=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["user", "business"], name="uniq_user_business"
            ),
        ]
        indexes = [
            models.Index(fields=["business", "role"]),
            models.Index(fields=["user", "is_active"]),
        ]

    def __str__(self) -> str:
        return f"{self.user} -> {self.business} ({self.role})"


class UserProfile(TimeStampedModel):
    """Optional extension fields for staff/owners (not end customers)."""

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="profile"
    )

    # If you later enable phone-based login for staff, keep it here.
    phone_e164 = models.CharField(max_length=32, blank=True, null=True)

    # UI / preference fields
    preferred_language = models.CharField(max_length=16, blank=True, null=True)

    class Meta:
        indexes = [
            models.Index(fields=["phone_e164"]),
        ]

    def __str__(self) -> str:
        return f"Profile({self.user})"
