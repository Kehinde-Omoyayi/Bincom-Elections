from django import forms

from .models import LGA, Party, Ward


class LGASelectionForm(forms.Form):
    lga = forms.ModelChoiceField(
        queryset=LGA.objects.none(),
        empty_label="Choose a local government",
        label="Local government",
        widget=forms.Select(attrs={"class": "form-control"}),
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["lga"].queryset = LGA.objects.filter(
            state__state_id=25
        ).order_by("lga_name")


class NewPollingUnitForm(forms.Form):
    lga = forms.ModelChoiceField(
        queryset=LGA.objects.none(),
        empty_label="Select a local government first",
        label="Local government",
        widget=forms.Select(attrs={"class": "form-control", "id": "id_lga"}),
    )
    ward = forms.ModelChoiceField(
        queryset=Ward.objects.none(),
        empty_label="Select a ward",
        label="Ward",
        widget=forms.Select(attrs={"class": "form-control", "id": "id_ward", "disabled": True}),
    )
    polling_unit_name = forms.CharField(
        max_length=50,
        label="Polling unit name",
        widget=forms.TextInput(attrs={"class": "form-control", "placeholder": "Enter the polling unit name"}),
    )
    description = forms.CharField(
        required=False,
        label="Description (optional)",
        widget=forms.Textarea(attrs={"class": "form-control", "rows": 3}),
    )


    def __init__(self, *args, **kwargs):
        self.parties = list(kwargs.pop("parties", Party.objects.order_by("id")))
        super().__init__(*args, **kwargs)
        self.fields["lga"].queryset = LGA.objects.filter(
            state__state_id=25
        ).order_by("lga_name")

        if self.is_bound:
            lga_value = self.data.get("lga")
            if lga_value and str(lga_value).isdigit():
                self.fields["ward"].queryset = Ward.objects.filter(
                    lga__uniqueid=int(lga_value)
                ).order_by("ward_name")
                self.fields["ward"].widget.attrs.pop("disabled", None)

        self.score_fields = []
        for party in self.parties:
            field_name = f"score_{party.pk}"
            self.fields[field_name] = forms.IntegerField(
                min_value=0,
                required=True,
                label=f"{party.party_name} votes",
                widget=forms.NumberInput(attrs={
                    "class": "form-control score-input",
                    "min": 0,
                    "step": 1,
                    "placeholder": "Enter votes",
                }),
            )
            self.score_fields.append((party, self[field_name]))

    def clean(self):
        cleaned = super().clean()
        lga = cleaned.get("lga")
        ward = cleaned.get("ward")

        if lga and ward and ward.lga_id != lga.pk:
            self.add_error("ward", "Select a ward belonging to the chosen local government.")

        if not self.parties:
            raise forms.ValidationError(
                "No parties are available. Import bincom_test.sql before entering a result."
            )
        return cleaned
