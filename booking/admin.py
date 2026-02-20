from django.contrib import admin

from .models import (
    Customer,
    Service,
    AvailabilityRule,
    TimeOff,
    Appointment,
    SlotReservation,
)


@admin.register(Customer)
class CustomerAdmin(admin.ModelAdmin):
    list_display = (
        "__str__",
        "business",
        "phone_e164",
        "email",
        "opt_in_whatsapp",
        "created_at",
    )
    search_fields = ("phone_e164", "name", "email", "business__name")
    list_filter = ("opt_in_whatsapp", "business")
    readonly_fields = ("created_at", "updated_at")
    autocomplete_fields = ("user", "business")


@admin.register(Service)
class ServiceAdmin(admin.ModelAdmin):
    list_display = ("name", "business", "duration_minutes", "is_active", "created_at")
    search_fields = ("name", "business__name")
    list_filter = ("is_active", "business")
    readonly_fields = ("created_at", "updated_at")


@admin.register(AvailabilityRule)
class AvailabilityRuleAdmin(admin.ModelAdmin):
    list_display = ("business", "weekday", "start_time", "end_time", "is_active")
    list_filter = ("business", "weekday", "is_active")
    search_fields = ("business__name",)
    readonly_fields = ("created_at", "updated_at")


@admin.register(TimeOff)
class TimeOffAdmin(admin.ModelAdmin):
    list_display = ("business", "start_dt", "end_dt", "reason")
    search_fields = ("business__name", "reason")
    list_filter = ("business",)
    readonly_fields = ("created_at", "updated_at")


@admin.register(Appointment)
class AppointmentAdmin(admin.ModelAdmin):
    list_display = (
        "service",
        "business",
        "customer",
        "start",
        "end",
        "status",
        "source",
        "created_at",
    )
    search_fields = (
        "service__name",
        "customer__phone_e164",
        "customer__name",
        "business__name",
    )
    list_filter = ("status", "source", "business")
    readonly_fields = ("created_at", "updated_at")
    autocomplete_fields = ("service", "customer", "business")
    list_select_related = ("service", "customer", "business")


@admin.register(SlotReservation)
class SlotReservationAdmin(admin.ModelAdmin):
    list_display = (
        "business",
        "service",
        "customer",
        "start",
        "end",
        "status",
        "expires_at",
    )
    search_fields = ("external_id", "customer__phone_e164", "business__name")
    list_filter = ("status", "business")
    readonly_fields = ("created_at", "updated_at")
    autocomplete_fields = ("service", "customer", "business")
