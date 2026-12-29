from django.urls import path

from . import views

app_name = "elections"

urlpatterns = [
    path("", views.dashboard, name="dashboard"),
    path("polling-units/", views.polling_unit_list, name="polling_unit_list"),
    path("polling-units/<int:pk>/", views.polling_unit_detail, name="polling_unit_detail"),
    path("lga-results/", views.lga_results, name="lga_results"),
    path("polling-units/new/", views.new_polling_unit, name="new_polling_unit"),
    path("ajax/lgas/<int:lga_pk>/wards/", views.wards_for_lga, name="wards_for_lga"),
]
