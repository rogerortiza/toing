from django.urls import path

from .views import booking_view

urlpatterns = [
    path("b/<slug:business_slug>/book", booking_view, name="booking-view"),
]
