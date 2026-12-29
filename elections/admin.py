from django.contrib import admin

from .models import (
    AnnouncedLGAResult,
    LGA,
    Party,
    PollingUnit,
    PollingUnitResult,
    State,
    Ward,
)


@admin.register(State)
class StateAdmin(admin.ModelAdmin):
    list_display = ("state_id", "state_name")
    search_fields = ("state_name",)


@admin.register(LGA)
class LGAAdmin(admin.ModelAdmin):
    list_display = ("uniqueid", "lga_code", "lga_name", "state")
    list_filter = ("state",)
    search_fields = ("lga_name", "lga_code")


@admin.register(Ward)
class WardAdmin(admin.ModelAdmin):
    list_display = ("uniqueid", "ward_code", "ward_name", "lga")
    list_filter = ("lga",)
    search_fields = ("ward_name",)


@admin.register(Party)
class PartyAdmin(admin.ModelAdmin):
    list_display = ("id", "party_id", "party_name")
    search_fields = ("party_id", "party_name")


class PollingUnitResultInline(admin.TabularInline):
    model = PollingUnitResult
    extra = 0


@admin.register(PollingUnit)
class PollingUnitAdmin(admin.ModelAdmin):
    exclude = ("polling_unit_id", "polling_unit_number")
    list_display = ("uniqueid", "polling_unit_name", "polling_unit_number", "lga", "ward")
    list_filter = ("lga",)
    search_fields = ("polling_unit_name", "polling_unit_number", "uniqueid")
    inlines = (PollingUnitResultInline,)


@admin.register(AnnouncedLGAResult)
class AnnouncedLGAResultAdmin(admin.ModelAdmin):
    list_display = ("result_id", "lga_code", "party_abbreviation", "party_score")
    list_filter = ("lga_code", "party_abbreviation")
