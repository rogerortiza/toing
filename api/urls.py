from django.urls import path

from .views import (
    SlotsView,
    AppointmentCreateView,
    AppointmentCancelView,
    AppointmentRescheduleView,
)

urlpatterns = [
    path("v1/slots/", SlotsView.as_view(), name="api-slots"),
    path(
        "v1/appointments/",
        AppointmentCreateView.as_view(),
        name="api-appointments-create",
    ),
    path(
        "v1/appointments/cancel/",
        AppointmentCancelView.as_view(),
        name="api-appointments-cancel",
    ),
    path(
        "v1/appointments/reschedule/",
        AppointmentRescheduleView.as_view(),
        name="api-appointments-reschedule",
    ),
]
