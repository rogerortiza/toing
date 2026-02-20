from dataclasses import dataclass
from datetime import datetime, time, timedelta
from typing import Iterable, List, Tuple
import logging

from django.db import transaction
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.models import Business
from booking.models import Appointment, AvailabilityRule, Customer, Service, TimeOff

from integrations.twilio_client import send_whatsapp_message

from .serializers import (
    AppointmentCancelSerializer,
    AppointmentCreateSerializer,
    AppointmentRescheduleSerializer,
    AppointmentSerializer,
    SlotQuerySerializer,
)

try:
    from zoneinfo import ZoneInfo
except Exception:  # pragma: no cover
    ZoneInfo = None  # type: ignore


# Set up module logger
logger = logging.getLogger(__name__)


# ---- Slot calculation helpers ----


@dataclass(frozen=True)
class Interval:
    start: datetime
    end: datetime

    def overlaps(self, other: "Interval") -> bool:
        return self.start < other.end and other.start < self.end


def _ensure_aware(dt: datetime, tz: "ZoneInfo") -> datetime:
    if timezone.is_naive(dt):
        return dt.replace(tzinfo=tz)
    return dt.astimezone(tz)


def _date_to_range(d: datetime.date, tz: "ZoneInfo") -> Tuple[datetime, datetime]:
    start = datetime(d.year, d.month, d.day, 0, 0, 0, tzinfo=tz)
    end = start + timedelta(days=1)
    return start, end


def _merge_intervals(intervals: List[Interval]) -> List[Interval]:
    if not intervals:
        return []
    intervals = sorted(intervals, key=lambda x: x.start)
    merged: List[Interval] = [intervals[0]]
    for it in intervals[1:]:
        last = merged[-1]
        if it.start <= last.end:
            merged[-1] = Interval(start=last.start, end=max(last.end, it.end))
        else:
            merged.append(it)
    return merged


def _subtract_intervals(
    avails: List[Interval], blocks: List[Interval]
) -> List[Interval]:
    """Subtract block intervals from availability intervals."""
    if not avails:
        return []
    if not blocks:
        return avails

    blocks = _merge_intervals(blocks)
    result: List[Interval] = []

    for a in avails:
        cursor = a.start
        for b in blocks:
            if b.end <= cursor:
                continue
            if b.start >= a.end:
                break
            # overlap between [cursor, a.end) and block b
            if b.start > cursor:
                result.append(Interval(cursor, min(b.start, a.end)))
            cursor = max(cursor, b.end)
            if cursor >= a.end:
                break
        if cursor < a.end:
            result.append(Interval(cursor, a.end))

    return result


def _iter_candidate_starts(
    window: Interval,
    step: timedelta,
    slot_len: timedelta,
) -> Iterable[Interval]:
    """Yield slot intervals fully contained in window."""
    start = window.start
    end_limit = window.end - slot_len
    while start <= end_limit:
        yield Interval(start=start, end=start + slot_len)
        start = start + step


def _get_business_tz(business: Business):
    if ZoneInfo is None:
        return timezone.get_current_timezone()
    try:
        return ZoneInfo(business.timezone)
    except Exception:
        return timezone.get_current_timezone()


def _availability_windows(
    business_id: int, range_start: datetime, range_end: datetime
) -> List[Interval]:
    """Build availability windows from weekly rules for the date(s) in range."""
    # We iterate day by day in the business TZ range.
    # Note: `range_start` and `range_end` are expected in business TZ.
    windows: List[Interval] = []

    day_cursor = range_start.replace(hour=0, minute=0, second=0, microsecond=0)
    while day_cursor < range_end:
        weekday = day_cursor.weekday()  # Monday=0
        day_end = day_cursor + timedelta(days=1)

        rules = AvailabilityRule.objects.filter(
            business_id=business_id,
            weekday=weekday,
            is_active=True,
        )

        for r in rules:
            start_dt = day_cursor.replace(
                hour=r.start_time.hour,
                minute=r.start_time.minute,
                second=0,
                microsecond=0,
            )
            end_dt = day_cursor.replace(
                hour=r.end_time.hour,
                minute=r.end_time.minute,
                second=0,
                microsecond=0,
            )
            # defensive: if rule crosses midnight, clamp into same day (v1)
            if end_dt <= start_dt:
                continue
            # clamp to requested range
            w_start = max(start_dt, range_start)
            w_end = min(end_dt, range_end)
            if w_end > w_start:
                windows.append(Interval(w_start, w_end))

        day_cursor = day_end

    return _merge_intervals(windows)


def _blocking_intervals(
    business_id: int, range_start: datetime, range_end: datetime
) -> List[Interval]:
    blocks: List[Interval] = []

    # TimeOff blocks
    for t in TimeOff.objects.filter(
        business_id=business_id,
        start_dt__lt=range_end,
        end_dt__gt=range_start,
    ):
        blocks.append(
            Interval(start=max(t.start_dt, range_start), end=min(t.end_dt, range_end))
        )

    # Existing appointments (only those that should block time)
    for a in Appointment.objects.filter(
        business_id=business_id,
        start__lt=range_end,
        end__gt=range_start,
        status__in=[Appointment.Status.BOOKED, Appointment.Status.PENDING],
    ):
        blocks.append(
            Interval(start=max(a.start, range_start), end=min(a.end, range_end))
        )

    return _merge_intervals(blocks)


def _compute_slots(
    business: Business,
    service: Service,
    range_start: datetime,
    range_end: datetime,
    step_minutes: int = 15,
    max_slots: int = 80,
) -> List[Interval]:
    """Compute available slot intervals in [range_start, range_end) in business timezone."""

    tz = _get_business_tz(business)
    range_start = _ensure_aware(range_start, tz)
    range_end = _ensure_aware(range_end, tz)

    # Slot length includes buffers around the service.
    slot_len = timedelta(
        minutes=service.buffer_before_minutes
        + service.duration_minutes
        + service.buffer_after_minutes
    )
    step = timedelta(minutes=step_minutes)

    avails = _availability_windows(business.id, range_start, range_end)
    blocks = _blocking_intervals(business.id, range_start, range_end)

    free_windows = _subtract_intervals(avails, blocks)

    slots: List[Interval] = []
    for w in free_windows:
        for slot in _iter_candidate_starts(w, step=step, slot_len=slot_len):
            slots.append(slot)
            if len(slots) >= max_slots:
                return slots

    return slots


def _validate_slot_is_available(
    business: Business,
    service: Service,
    start: datetime,
) -> Tuple[datetime, datetime]:
    """Validate requested start produces an available slot. Returns (start,end)."""

    tz = _get_business_tz(business)
    start = _ensure_aware(start, tz)

    slot_len = timedelta(
        minutes=service.buffer_before_minutes
        + service.duration_minutes
        + service.buffer_after_minutes
    )
    end = start + slot_len

    # Validate within availability and not in timeoff/overlap.
    # Use a narrow range around the requested slot.
    candidate_slots = _compute_slots(
        business,
        service,
        start,
        end + timedelta(minutes=1),
        step_minutes=1,
        max_slots=500,
    )

    # A slot is valid if there's an interval with exact start.
    ok = any(s.start == start for s in candidate_slots)
    if not ok:
        raise ValueError("Slot no disponible")

    # Appointment start/end should NOT include buffers; we store pure service time.
    appt_start = start + timedelta(minutes=service.buffer_before_minutes)
    appt_end = appt_start + timedelta(minutes=service.duration_minutes)
    return appt_start, appt_end


# ---- API Views ----


class SlotsView(APIView):
    """List available slots.

    GET /api/v1/slots/?business=<id>&service=<id>&date=YYYY-MM-DD
    or
    GET /api/v1/slots/?business=<id>&service=<id>&start=<iso>&end=<iso>

    Returns: {"slots": [{"start":..., "end":...}, ...]}
    """

    def get(self, request):
        q = SlotQuerySerializer(data=request.query_params)
        q.is_valid(raise_exception=True)
        params = q.validated_data

        business = get_object_or_404(Business, pk=params["business"], is_active=True)
        service = get_object_or_404(
            Service, pk=params["service"], business=business, is_active=True
        )

        tz = _get_business_tz(business)

        if params.get("start") and params.get("end"):
            range_start = _ensure_aware(params["start"], tz)
            range_end = _ensure_aware(params["end"], tz)
        else:
            d = params["date"]
            range_start, range_end = _date_to_range(d, tz)

        slots = _compute_slots(business, service, range_start, range_end)

        # Return pure service time (without buffers) to show to users.
        # Also: do not return slots in the past (common when booking for "today").
        now_in_tz = timezone.now().astimezone(tz)
        grace = timedelta(minutes=1)

        out = []
        for s in slots:
            show_start = s.start + timedelta(minutes=service.buffer_before_minutes)
            show_end = show_start + timedelta(minutes=service.duration_minutes)

            if show_start <= now_in_tz + grace:
                continue

            out.append({"start": show_start, "end": show_end})

        return Response({"slots": out})


class AppointmentCreateView(APIView):
    """Create an appointment.

    POST /api/v1/appointments/
    Body: {business, service, phone_e164, name?, email?, start, client_request_id?}

    `start` must be timezone-aware.
    """

    def post(self, request):
        s = AppointmentCreateSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        data = s.validated_data

        business = get_object_or_404(Business, pk=data["business"], is_active=True)
        service = get_object_or_404(
            Service, pk=data["service"], business=business, is_active=True
        )

        phone = data["phone_e164"]
        name = (data.get("name") or "").strip() or None
        email = (data.get("email") or "").strip() or None
        requested_start = data["start"]

        # Optional idempotency (simple): if provided, avoid duplicates created by retries.
        client_request_id = (data.get("client_request_id") or "").strip() or None

        with transaction.atomic():
            customer, _ = Customer.objects.get_or_create(
                business=business,
                phone_e164=phone,
                defaults={"name": name, "email": email},
            )
            # light update if fields are missing
            changed = False
            if name and not customer.name:
                customer.name = name
                changed = True
            if email and not customer.email:
                customer.email = email
                changed = True
            if changed:
                customer.save(update_fields=["name", "email", "updated_at"])

            # Idempotency check
            if client_request_id:
                existing = (
                    Appointment.objects.filter(
                        business=business,
                        customer=customer,
                        metadata__client_request_id=client_request_id,
                    )
                    .order_by("-created_at")
                    .first()
                )
                if existing:
                    return Response(
                        AppointmentSerializer(existing).data, status=status.HTTP_200_OK
                    )

            # Validate slot availability and compute actual appointment time
            try:
                appt_start, appt_end = _validate_slot_is_available(
                    business, service, requested_start
                )
            except ValueError:
                return Response(
                    {"detail": "El slot no está disponible"},
                    status=status.HTTP_409_CONFLICT,
                )

            # Lock competing appointments in overlapping window to reduce race.
            Appointment.objects.select_for_update().filter(
                business=business,
                start__lt=appt_end,
                end__gt=appt_start,
                status__in=[Appointment.Status.BOOKED, Appointment.Status.PENDING],
            )

            # Double-check overlap after lock
            if Appointment.objects.filter(
                business=business,
                start__lt=appt_end,
                end__gt=appt_start,
                status__in=[Appointment.Status.BOOKED, Appointment.Status.PENDING],
            ).exists():
                return Response(
                    {"detail": "El slot no está disponible"},
                    status=status.HTTP_409_CONFLICT,
                )

            appt = Appointment.objects.create(
                business=business,
                service=service,
                customer=customer,
                start=appt_start,
                end=appt_end,
                status=Appointment.Status.BOOKED,
                source=Appointment.Source.API,
                metadata={
                    "client_request_id": client_request_id,
                    "requested_start": requested_start.isoformat(),
                },
            )

            # Best-effort WhatsApp confirmation (does not block booking if Twilio fails)
            logger.debug(
                "Sending WhatsApp confirmation: to=%s business_id=%s appointment_id=%s",
                customer.phone_e164,
                business.id,
                appt.id,
            )
            try:
                appt_start_local = appt.start.astimezone(_get_business_tz(business))
                when = appt_start_local.strftime("%d/%m/%Y %H:%M")
                duration_min = int((appt.end - appt.start).total_seconds() // 60)

                msg = (
                    f"✅ Cita confirmada en {business.name}.\n"
                    f"Servicio: {service.name}\n"
                    f"Fecha y hora: {when}\n"
                    f"Duración: {duration_min} min\n\n"
                    "Si necesitas cancelar o reprogramar, responde a este WhatsApp."
                )

                sid = send_whatsapp_message(
                    to_e164=customer.phone_e164,
                    from_e164=getattr(business, "whatsapp_phone_e164", "") or None,
                    body=msg,
                    business_id=business.id,
                    customer_id=customer.id,
                    appointment_id=appt.id,
                )

                if sid:
                    appt.metadata = {**(appt.metadata or {}), "twilio_confirm_sid": sid}
                    appt.save(update_fields=["metadata", "updated_at"])
                else:
                    logger.info(
                        "send_whatsapp_message returned no sid (outbound likely disabled). appointment_id=%s",
                        appt.id,
                    )
            except Exception:
                logger.exception(
                    "Failed to send WhatsApp confirmation for appointment_id=%s",
                    appt.id,
                )

        return Response(
            AppointmentSerializer(appt).data, status=status.HTTP_201_CREATED
        )


class AppointmentCancelView(APIView):
    """Cancel an appointment.

    POST /api/v1/appointments/cancel/
    Body: {business, appointment_id, reason?}
    """

    def post(self, request):
        s = AppointmentCancelSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        data = s.validated_data

        business = get_object_or_404(Business, pk=data["business"], is_active=True)
        appt = get_object_or_404(
            Appointment, pk=data["appointment_id"], business=business
        )

        if appt.status == Appointment.Status.CANCELLED:
            return Response(AppointmentSerializer(appt).data, status=status.HTTP_200_OK)

        appt.status = Appointment.Status.CANCELLED
        appt.cancel_reason = (data.get("reason") or "").strip() or None
        appt.save(update_fields=["status", "cancel_reason", "updated_at"])

        return Response(AppointmentSerializer(appt).data, status=status.HTTP_200_OK)


class AppointmentRescheduleView(APIView):
    """Reschedule an appointment.

    POST /api/v1/appointments/reschedule/
    Body: {business, appointment_id, start}
    """

    def post(self, request):
        s = AppointmentRescheduleSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        data = s.validated_data

        business = get_object_or_404(Business, pk=data["business"], is_active=True)
        appt = get_object_or_404(
            Appointment, pk=data["appointment_id"], business=business
        )

        if appt.status == Appointment.Status.CANCELLED:
            return Response(
                {"detail": "No puedes reprogramar una cita cancelada"},
                status=status.HTTP_400_BAD_REQUEST,
            )

        service = appt.service
        new_requested_start = data["start"]

        with transaction.atomic():
            try:
                new_start, new_end = _validate_slot_is_available(
                    business, service, new_requested_start
                )
            except ValueError:
                return Response(
                    {"detail": "El nuevo slot no está disponible"},
                    status=status.HTTP_409_CONFLICT,
                )

            # lock overlapping appointments excluding itself
            Appointment.objects.select_for_update().filter(
                business=business,
                start__lt=new_end,
                end__gt=new_start,
                status__in=[Appointment.Status.BOOKED, Appointment.Status.PENDING],
            ).exclude(pk=appt.pk)

            if (
                Appointment.objects.filter(
                    business=business,
                    start__lt=new_end,
                    end__gt=new_start,
                    status__in=[Appointment.Status.BOOKED, Appointment.Status.PENDING],
                )
                .exclude(pk=appt.pk)
                .exists()
            ):
                return Response(
                    {"detail": "El nuevo slot no está disponible"},
                    status=status.HTTP_409_CONFLICT,
                )

            appt.start = new_start
            appt.end = new_end
            appt.source = Appointment.Source.API
            appt.metadata = {
                **(appt.metadata or {}),
                "rescheduled_from": appt.start.isoformat(),
            }
            appt.save(
                update_fields=["start", "end", "source", "metadata", "updated_at"]
            )

        return Response(AppointmentSerializer(appt).data, status=status.HTTP_200_OK)
