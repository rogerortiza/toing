from django.contrib import admin

from .models import Business, BusinessMembership, UserProfile


@admin.register(Business)
class BusinessAdmin(admin.ModelAdmin):
    list_display = (
        "name",
        "slug",
        "timezone",
        "whatsapp_phone_e164",
        "is_active",
        "created_at",
    )
    list_filter = ("is_active", "timezone")
    search_fields = ("name", "slug", "whatsapp_phone_e164", "contact_email")
    readonly_fields = ("created_at", "updated_at")
    ordering = ("name",)


@admin.register(BusinessMembership)
class BusinessMembershipAdmin(admin.ModelAdmin):
    list_display = ("user", "business", "role", "is_active", "created_at")
    list_filter = ("role", "is_active", "business")
    search_fields = (
        "user__username",
        "user__email",
        "business__name",
        "business__slug",
    )
    readonly_fields = ("created_at", "updated_at")
    autocomplete_fields = ("user", "business")


@admin.register(UserProfile)
class UserProfileAdmin(admin.ModelAdmin):
    list_display = ("user", "phone_e164", "preferred_language", "created_at")
    search_fields = ("user__username", "user__email", "phone_e164")
    readonly_fields = ("created_at", "updated_at")
    autocomplete_fields = ("user",)
