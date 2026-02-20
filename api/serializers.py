import re
from datetime import date, datetime

from django.utils import timezone
from rest_framework import serializers

from accounts.models import Business
from booking.models import Appointment, Customer, Service


_E164_RE = re.compile(r"^\+?[1-9]\d{7,14}$")


def _validate_e164(value: str) -> str:
    v = (value or "").strip()
    if not _E164_RE.match(v):
        raise serializers.ValidationError(
            "phone_e164 debe estar en formato E.164 (ej. +521234567890)."
        )
    # Normalize: ensure leading +
    if not v.startswith("+"):
        v = "+" + v
    return v


class BusinessRefSerializer(serializers.Serializer):
    """Common business reference by id."""

    business = serializers.IntegerField()

    def validate_business(self, value: int) -> int:
        if not Business.objects.filter(pk=value, is_active=True).exists():
            raise serializers.ValidationError("Business inválido o inactivo")
        return value


class ServiceSerializer(serializers.ModelSerializer):
    class Meta:
        model = Service
        fields = [
            "id",
            "business",
            "name",
            "description",
            "duration_minutes",
            "buffer_before_minutes",
            "buffer_after_minutes",
            "price_amount",
            "price_currency",
            "is_active",
            "created_at",
            "updated_at",
        ]


class CustomerSerializer(serializers.ModelSerializer):
    phone_e164 = serializers.CharField()

    class Meta:
        model = Customer
        fields = [
            "id",
            "business",
            "phone_e164",
            "name",
            "email",
            "opt_in_whatsapp",
            "created_at",
            "updated_at",
        ]

    def validate_phone_e164(self, value: str) -> str:
        return _validate_e164(value)


class SlotQuerySerializer(serializers.Serializer):
    """Query params for listing available slots."""

    business = serializers.IntegerField()
    service = serializers.IntegerField()

    # Preferred input: YYYY-MM-DD
    date = serializers.DateField(required=False)

    # Optional: allow explicit datetime range (ISO-8601). If provided, overrides `date`.
    start = serializers.DateTimeField(required=False)
    end = serializers.DateTimeField(required=False)

    def validate_business(self, value: int) -> int:
        if not Business.objects.filter(pk=value, is_active=True).exists():
            raise serializers.ValidationError("Business inválido o inactivo")
        return value

    def validate(self, attrs: dict) -> dict:
        has_date = "date" in attrs and attrs["date"] is not None
        has_range = (
            "start" in attrs
            and "end" in attrs
            and attrs.get("start")
            and attrs.get("end")
        )

        if not has_date and not has_range:
            raise serializers.ValidationError(
                "Debes enviar `date` o (`start` y `end`)."
            )

        if has_range:
            if attrs["end"] <= attrs["start"]:
                raise serializers.ValidationError("`end` debe ser mayor que `start`.")

        return attrs


class SlotSerializer(serializers.Serializer):
    """Represents a concrete available slot."""

    start = serializers.DateTimeField()
    end = serializers.DateTimeField()


class AppointmentSerializer(serializers.ModelSerializer):
    service = ServiceSerializer(read_only=True)
    customer = CustomerSerializer(read_only=True)

    class Meta:
        model = Appointment
        fields = [
            "id",
            "business",
            "service",
            "customer",
            "start",
            "end",
            "status",
            "source",
            "notes",
            "cancel_reason",
            "metadata",
            "created_at",
            "updated_at",
        ]


class AppointmentCreateSerializer(serializers.Serializer):
    """Create an appointment. This endpoint is intended for public booking flows."""

    business = serializers.IntegerField()
    service = serializers.IntegerField()

    phone_e164 = serializers.CharField()
    name = serializers.CharField(required=False, allow_blank=True)
    email = serializers.EmailField(required=False, allow_null=True, allow_blank=True)

    start = serializers.DateTimeField()

    # Optional safety/idempotency field
    client_request_id = serializers.CharField(required=False, allow_blank=True)

    def validate_business(self, value: int) -> int:
        if not Business.objects.filter(pk=value, is_active=True).exists():
            raise serializers.ValidationError("Business inválido o inactivo")
        return value

    def validate_phone_e164(self, value: str) -> str:
        return _validate_e164(value)

    def validate(self, attrs: dict) -> dict:
        # Ensure start is in the future (allow small skew)
        start: datetime = attrs["start"]
        if timezone.is_naive(start):
            raise serializers.ValidationError(
                "`start` debe incluir zona horaria (datetime aware)."
            )

        if start <= timezone.now() - timezone.timedelta(minutes=1):
            raise serializers.ValidationError("La fecha/hora debe ser en el futuro.")

        # Validate service belongs to business and active
        business_id = attrs["business"]
        service_id = attrs["service"]
        if not Service.objects.filter(
            pk=service_id, business_id=business_id, is_active=True
        ).exists():
            raise serializers.ValidationError("Service inválido para este business.")

        return attrs


class AppointmentCancelSerializer(serializers.Serializer):
    business = serializers.IntegerField()
    appointment_id = serializers.IntegerField()
    reason = serializers.CharField(required=False, allow_blank=True)

    def validate_business(self, value: int) -> int:
        if not Business.objects.filter(pk=value, is_active=True).exists():
            raise serializers.ValidationError("Business inválido o inactivo")
        return value


class AppointmentRescheduleSerializer(serializers.Serializer):
    business = serializers.IntegerField()
    appointment_id = serializers.IntegerField()
    start = serializers.DateTimeField()

    def validate_business(self, value: int) -> int:
        if not Business.objects.filter(pk=value, is_active=True).exists():
            raise serializers.ValidationError("Business inválido o inactivo")
        return value

    def validate(self, attrs: dict) -> dict:
        start: datetime = attrs["start"]
        if timezone.is_naive(start):
            raise serializers.ValidationError(
                "`start` debe incluir zona horaria (datetime aware)."
            )
        if start <= timezone.now() - timezone.timedelta(minutes=1):
            raise serializers.ValidationError(
                "La nueva fecha/hora debe ser en el futuro."
            )
        return attrs
