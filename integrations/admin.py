from django.contrib import admin

from .models import WhatsAppMessage


@admin.register(WhatsAppMessage)
class WhatsAppMessageAdmin(admin.ModelAdmin):
    list_display = (
        "created_at",
        "provider",
        "direction",
        "message_sid",
        "business",
        "customer",
        "from_e164",
        "to_e164",
        "short_body",
        "status",
    )
    list_filter = ("provider", "direction", "status", "created_at")
    search_fields = (
        "message_sid",
        "from_e164",
        "to_e164",
        "body",
        "business__name",
        "customer__phone_e164",
    )
    readonly_fields = ("created_at", "updated_at")
    date_hierarchy = "created_at"
    ordering = ("-created_at",)

    fieldsets = (
        (
            None,
            {
                "fields": (
                    "provider",
                    "direction",
                    "message_sid",
                    "status",
                )
            },
        ),
        (
            "Parties",
            {
                "fields": (
                    "business",
                    "customer",
                    "appointment",
                    "from_e164",
                    "to_e164",
                )
            },
        ),
        ("Content", {"fields": ("body",)}),
        ("Payload", {"fields": ("raw_payload",)}),
        ("Timestamps", {"fields": ("created_at", "updated_at")}),
    )

    @admin.display(description="Body")
    def short_body(self, obj: WhatsAppMessage) -> str:
        text = (obj.body or "").strip().replace("\n", " ")
        return text[:80] + ("…" if len(text) > 80 else "")
