from django.contrib import messages
from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import Count, Q, Sum
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone

from .forms import LGASelectionForm, NewPollingUnitForm
from .models import (
    AnnouncedLGAResult,
    LGA,
    Party,
    PollingUnit,
    PollingUnitResult,
    State,
    Ward,
)


def dashboard(request):
    context = {
        "state": State.objects.filter(pk=25).first(),
        "lga_count": LGA.objects.filter(state__state_id=25).count(),
        "ward_count": Ward.objects.filter(lga__state__state_id=25).count(),
        "polling_unit_count": PollingUnit.objects.count(),
        "result_count": PollingUnitResult.objects.count(),
        "party_count": Party.objects.count(),
        "recent_units": PollingUnit.objects.select_related("lga", "ward").order_by("-uniqueid")[:6],
    }
    return render(request, "elections/dashboard.html", context)


def polling_unit_list(request):
    query = request.GET.get("q", "").strip()
    units = PollingUnit.objects.select_related("lga", "ward")
    if query:
        match = Q(polling_unit_name__icontains=query) | Q(polling_unit_number__icontains=query)
        if query.isdigit():
            match |= Q(uniqueid=int(query)) | Q(polling_unit_id=int(query))
        units = units.filter(match)

    page = Paginator(units.order_by("uniqueid"), 25).get_page(request.GET.get("page"))
    return render(request, "elections/polling_unit_list.html", {
        "page": page,
        "query": query,
    })


def polling_unit_detail(request, pk):
    unit = get_object_or_404(
        PollingUnit.objects.select_related("lga", "ward"), uniqueid=pk
    )
    results = unit.results.select_related("party").order_by("result_id")
    total_votes = results.aggregate(total=Sum("party_score"))["total"] or 0
    return render(request, "elections/polling_unit_detail.html", {
        "unit": unit,
        "results": results,
        "total_votes": total_votes,
    })


def lga_results(request):
    form = LGASelectionForm(request.GET or None)
    selected_lga = None
    party_totals = []
    comparison_rows = []
    grand_total = 0

    if request.GET and form.is_valid():
        selected_lga = form.cleaned_data["lga"]

        # This is the required calculation. It reads ONLY polling-unit rows,
        # joins each row to its polling unit, filters by the selected LGA,
        # then sums recorded party scores. announced_lga_results is not used.
        party_totals = list(
            PollingUnitResult.objects.filter(polling_unit__lga=selected_lga)
            .values("party_id", "party__party_name", "party__party_id", "party_abbreviation")
            .annotate(
                total_votes=Sum("party_score"),
                result_entries=Count("result_id"),
                polling_units=Count("polling_unit_id", distinct=True),
            )
            .order_by("party_id")
        )
        grand_total = sum(row["total_votes"] for row in party_totals)

        # Official announced LGA values are fetched separately and shown only
        # in the comparison section below, never as the calculated totals.
        official_rows = AnnouncedLGAResult.objects.filter(
            lga_code=str(selected_lga.lga_code)
        ).values("party_abbreviation", "party_score")
        official_comparison = {}
        for row in official_rows:
            official_comparison[row["party_abbreviation"]] = row["party_score"]

        totals_by_party = {row["party_id"]: row for row in party_totals}
        for party in Party.objects.order_by("id"):
            total_row = totals_by_party.get(party.pk)
            polling_unit_total = total_row["total_votes"] if total_row else None
            announced = official_comparison.get(party.result_code)
            comparison_rows.append({
                "party_name": party.party_name,
                "result_code": party.result_code,
                "polling_unit_total": polling_unit_total,
                "announced_score": announced,
                "difference": (
                    polling_unit_total - announced
                    if polling_unit_total is not None and announced is not None
                    else None
                ),
            })

    return render(request, "elections/lga_results.html", {
        "form": form,
        "selected_lga": selected_lga,
        "party_totals": party_totals,
        "comparison_rows": comparison_rows,
        "grand_total": grand_total,
    })


def wards_for_lga(request, lga_pk):
    lga = get_object_or_404(LGA, pk=lga_pk, state__state_id=25)
    wards = Ward.objects.filter(lga=lga).order_by("ward_name")
    return JsonResponse({
        "wards": [{"id": ward.pk, "name": ward.ward_name} for ward in wards]
    })


def new_polling_unit(request):
    parties = Party.objects.order_by("id")
    form = NewPollingUnitForm(request.POST or None, parties=parties)

    if request.method == "POST" and form.is_valid():
        data = form.cleaned_data
        lga = data["lga"]
        ward = data["ward"]
        username = request.user.get_username() if request.user.is_authenticated else "Web user"
        forwarded = request.META.get("HTTP_X_FORWARDED_FOR", "")
        ip_address = forwarded.split(",")[0].strip() if forwarded else request.META.get("REMOTE_ADDR", "")
        submitted_at = timezone.now()

        with transaction.atomic():
            unit = PollingUnit.objects.create(
                lga=lga,
                ward=ward,
                polling_unit_name=data["polling_unit_name"],
                description=data["description"],
                entered_by_user=username[:50],
                date_entered=submitted_at,
                user_ip_address=ip_address[:50],
            )

            result_rows = [
                PollingUnitResult(
                    polling_unit=unit,
                    party=party,
                    party_abbreviation=party.result_code,
                    party_score=data[f"score_{party.pk}"],
                    entered_by_user=username[:50],
                    date_entered=submitted_at,
                    user_ip_address=ip_address[:50],
                )
                for party in parties
            ]
            PollingUnitResult.objects.bulk_create(result_rows)

        messages.success(
            request,
            f"Polling unit {unit.polling_unit_number} was created automatically "
            f"(database record #{unit.uniqueid}) with all {len(result_rows)} party results.",
        )
        return redirect("elections:polling_unit_detail", pk=unit.pk)

    return render(request, "elections/new_polling_unit.html", {
        "form": form,
        "party_fields": form.score_fields,
    })
