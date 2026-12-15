import re
from json.decoder import JSONDecodeError

import geojson
from django import forms
from django.core.exceptions import ObjectDoesNotExist
from django.core.exceptions import ValidationError
from django.urls.base import reverse
from django.utils.html import format_html
from django.utils.html import format_html_join
from django.utils.safestring import mark_safe

from utils.categories_juridiques import CATEGORIES_JURIDIQUES_NIVEAU_II
from utils.codes_nace import CODES_NACE
from utils.combustibles import COMBUSTIBLES
from utils.forms import DsfrForm
from utils.forms import DsfrFormSet
from utils.pays import CODES_PAYS_ISO_3166_1

NON_PERTINENT_FIELD_NAME = "non_pertinent"


def create_multiform_from_schema(
    schema,
    rapport_vsme,
    id_tableau_ligne_ajoutee=None,
    infos_preremplissage=None,
):
    indicateur_url = reverse(
        "vsme:indicateur_vsme",
        args=[rapport_vsme.id, schema["schema_id"]],
    )

    class _MultiForm:
        Forms = []
        si_pertinent = schema.get("si_pertinent", False)
        preremplissage = infos_preremplissage

        def __init__(self, *args, **kwargs):
            if self.preremplissage:
                kwargs["initial"] = self.preremplissage["initial"]
            self.forms = []
            for Form in self.Forms:
                self.forms.append(Form(*args, **kwargs))
            self.customize_fields()

            if self.si_pertinent:
                # désactive tous les champs du multiform (sauf le champ non pertinent)
                # lorsque le multiform est initialisé avec une valeur positive du champ non pertinent.
                # Si le multiform est initialisé à la fois avec les données d'un dictionnaire initial
                # et celles d'un dictionnaire data (postées par l'utilisateur)
                # c'est les données postées qui prévalent
                self.non_pertinent = None
                if kwargs and kwargs.get("initial"):
                    self.non_pertinent = kwargs["initial"].get(NON_PERTINENT_FIELD_NAME)
                if args:
                    data = args[0]
                    self.non_pertinent = data.get(NON_PERTINENT_FIELD_NAME)
                if self.non_pertinent:
                    self.disable_fields()

        @classmethod
        def add_Form(cls, Form):
            cls.Forms.append(Form)

        def is_valid(self):
            return all([form.is_valid() for form in self.forms])

        @property
        def cleaned_data(self):
            cleaned_data = {}
            for form in self.forms:
                cleaned_data.update(form.cleaned_data)
            return cleaned_data

        def customize_fields(self):
            for form in self.forms:
                if isinstance(form, forms.Form):
                    for field in form.fields:
                        self.customize_field(form, field)
                else:  # FormSet
                    for index, form_table in enumerate(form.forms):
                        for field in form_table.fields:
                            self.customize_field(form_table, field, index)

        def customize_field(self, form, field_name, index=None):
            if hasattr(form.fields[field_name], "trigger_computed_fields"):
                triggered_fields = form.fields[field_name].trigger_computed_fields
                hx_indicators = [
                    f"#htmx-indicator-{field}" for field in triggered_fields
                ]
                if index is not None:
                    hx_indicators = [
                        hx_indicator + f"-{index}" for hx_indicator in hx_indicators
                    ]
                hx_indicator = ", ".join(hx_indicators)
                form.fields[field_name].widget.attrs.update(
                    {
                        "hx-post": indicateur_url,
                        "hx-trigger": "input changed delay:500ms",
                        "hx-indicator": hx_indicator,
                    }
                )

        def disable_fields(self):
            # désactive tous les champs sauf le champ non pertinent
            for form in self.forms:
                if isinstance(form, forms.Form):
                    for field in form.fields:
                        if field != NON_PERTINENT_FIELD_NAME:
                            form.fields[field].disabled = True
                            form.fields[field].required = False
                else:  # FormSet
                    form.min_num = 0
                    form.validate_min = False
                    for form_table in form.forms:
                        for field in form_table.fields:
                            form_table.fields[field].disabled = True
                            form_table.fields[field].required = False

        def disable_all_fields(self):
            self.disable_fields()
            # désactive aussi le champ non pertinent si présent
            if self.si_pertinent:
                self.forms[0].fields[NON_PERTINENT_FIELD_NAME].disabled = True

    def _dynamicform_factory():
        class _DynamicForm(DsfrForm):
            extra_validator = calculate_form_extra_validator(schema["schema_id"])

            def clean(self):
                cleaned_data = super().clean()
                if self.extra_validator:
                    self.extra_validator(cleaned_data)
                return cleaned_data

        return _DynamicForm

    _DynamicForm = _dynamicform_factory()

    if si_pertinent := schema.get("si_pertinent", False):
        _DynamicForm.base_fields[NON_PERTINENT_FIELD_NAME] = forms.BooleanField(
            label=si_pertinent if type(si_pertinent) == str else "Non pertinent",
            required=False,
            widget=forms.BooleanField.widget(attrs={"hx-post": indicateur_url}),
        )
    fields = schema["champs"]
    for field in fields:
        field_name = field["id"]
        field_type = field["type"]

        match field_type:
            case (
                "texte"
                | "texte_long"
                | "nombre_entier"
                | "nombre_decimal"
                | "date"
                | "choix_binaire"
                | "choix_binaire_radio"
                | "choix_unique"
                | "choix_multiple"
                | "auto_id"
            ):
                _DynamicForm.base_fields[field_name] = create_simple_field_from_schema(
                    field, rapport_vsme
                )
            case "tableau" | "tableau_lignes_fixes":
                if _DynamicForm.base_fields:
                    _MultiForm.add_Form(_DynamicForm)
                    _DynamicForm = _dynamicform_factory()
                if id_tableau_ligne_ajoutee == field_name:
                    extra = 1
                else:
                    extra = 0
                FormSet = create_Formset_from_schema(field, rapport_vsme, extra=extra)

                _MultiForm.add_Form(FormSet)

    if _DynamicForm.base_fields:
        _MultiForm.add_Form(_DynamicForm)

    return _MultiForm


def create_simple_field_from_schema(field_schema, rapport_vsme):
    field_name = field_schema["id"]
    field_type = field_schema["type"]
    field_kwargs = {
        "label": field_schema.get("label", field_name),
        "required": field_schema.get("obligatoire", False),
    }
    if description := field_schema.get("description"):
        field_kwargs["help_text"] = description
    match field_type:
        case "auto_id":
            field_kwargs["min_value"] = 1
            field_kwargs["required"] = True
            field = forms.IntegerField(**field_kwargs)
            field.auto_id = True
        case "texte":
            field_kwargs["max_length"] = field_schema.get("max_length", 400)
            if suggestions := field_schema.get("suggestions"):
                widget = DatalistTextInput(options=suggestions)
            else:
                widget = None
            field = forms.CharField(
                widget=widget,
                **field_kwargs,
            )
            # Suppression de la contrainte en HTML, sinon le navigateur tronque
            # silencieusement la copie de l'utilisateur.
            # La validation serveur affichera une erreur explicite.
            field.widget.attrs.pop("maxlength", None)
        case "texte_long":
            rows = field_schema.get("nombre_lignes")
            attrs = {"rows": rows} if rows else None
            field = forms.CharField(
                widget=forms.Textarea(attrs),
                **field_kwargs,
            )
        case "nombre_entier" | "auto_id":
            field_kwargs["min_value"] = field_schema.get("min")
            field_kwargs["max_value"] = field_schema.get("max")
            field = forms.IntegerField(**field_kwargs)
        case "nombre_decimal":
            field_kwargs["min_value"] = field_schema.get("min")
            field_kwargs["max_value"] = field_schema.get("max")
            field = forms.DecimalField(**field_kwargs)
        case "date":
            field = forms.DateField(
                widget=forms.DateInput(format="%Y-%m-%d", attrs={"type": "date"}),
                **field_kwargs,
            )
        case "choix_binaire":
            field = forms.BooleanField(**field_kwargs)
        case "choix_binaire_radio":
            field_kwargs["required"] = True
            field = forms.TypedChoiceField(
                coerce=lambda x: x == "True",
                choices=[(True, "Oui"), (False, "Non")],
                widget=forms.RadioSelect(),
                **field_kwargs,
            )
        case "choix_unique" | "choix_multiple":
            choices = calculate_choices(field_schema["choix"], rapport_vsme)
            if field_schema["choix"] == "CHOIX_PAYS":
                field_kwargs["initial"] = ("FRA", "FRANCE")
            if type_choix := field_schema.get("type_choix"):
                match type_choix:
                    case "nombre_entier":
                        field_kwargs["coerce"] = int
                        field_kwargs["empty_value"] = None
            if field_type == "choix_unique":
                field = forms.TypedChoiceField(choices=choices, **field_kwargs)
            else:  # choix_multiple
                field = forms.TypedMultipleChoiceField(
                    widget=forms.CheckboxSelectMultiple,
                    choices=choices,
                    **field_kwargs,
                )
        case "geolocalisation":
            field = GeoField(**field_kwargs)
        case _:
            raise Exception(f"Type inconnu : {field_type}")

    if computed_fields := field_schema.get("provoque_calcul_des_champs", False):
        field.trigger_computed_fields = computed_fields
    if field_schema.get("calculé", False):
        field.is_computed = True
        # Un champ calculé n'est jamais saisi par l'utilisateur, jamais stocké en base et ne doit pas provoquer d'erreur de validation
        field.clean = lambda x: None
    if "défaut" in field_schema:
        field.initial = field_schema["défaut"]
    return field


class GeoField(forms.CharField):
    geolocalisation = True

    def clean(self, value):
        cleaned_value = super().clean(value)
        minimized_cleaned_value = re.sub(
            r"\s+", "", cleaned_value
        )  # supprime tous les caractères d'espacement
        if not minimized_cleaned_value.startswith("["):
            minimized_cleaned_value = f"[{minimized_cleaned_value}]"
        try:
            coordonnees = geojson.loads(minimized_cleaned_value)
        except JSONDecodeError as e:
            raise ValidationError("Les coordonnées sont incorrectes") from e
        point = geojson.Point(coordonnees)
        polygon = geojson.Polygon(coordonnees)
        if not point.is_valid and not polygon.is_valid:
            raise ValidationError("Les coordonnées sont incorrectes")
        return minimized_cleaned_value


class DatalistTextInput(forms.TextInput):
    def __init__(self, options, attrs=None):
        super().__init__(attrs)
        self.options = options

    def render(self, name, value, attrs=None, renderer=None):
        self.datalist_id = f"datalist_{name}"

        # Ajoute l'attribut 'list' à l'input pour le lier à la datalist
        if attrs is None:
            attrs = {}
        attrs["list"] = self.datalist_id

        # Génère l'input standard
        input_html = super().render(name, value, attrs, renderer)

        # Génère la datalist avec les options
        datalist_html = self._render_datalist()

        # Combine l'input et la datalist
        return mark_safe(f"{input_html}{datalist_html}")

    def _render_datalist(self):
        options_html = format_html_join(
            "\n",
            "<option value='{}'></option>",
            ((option,) for option in self.options),
        )

        return format_html(
            "<datalist id='{}'>{}</datalist>",
            self.datalist_id,
            options_html,
        )


def create_Formset_from_schema(field_schema, rapport_vsme, extra=0):
    field_type = field_schema["type"]
    calculated_rows = calculate_rows(field_schema.get("lignes"), rapport_vsme)
    extra_validators = calculate_formset_extra_validators(
        field_schema["id"], rapport_vsme
    )
    auto_id_field = calculate_auto_id_field(field_schema["colonnes"])
    min_num = 1 if field_schema.get("obligatoire", False) else 0

    class TableauFormSet(DsfrFormSet):
        id = field_schema["id"]
        label = field_schema["label"]
        description = field_schema.get("description")
        columns = field_schema["colonnes"]

        def add_fields(self, form, index):
            super().add_fields(form, index)
            for column in self.columns:
                field_name = column["id"]
                form.fields[field_name] = create_simple_field_from_schema(
                    column, rapport_vsme
                )

        def clean(self):
            if any(self.errors):
                return  # Valide d'abord chaque formulaire individuellement

            for validator in extra_validators:
                validator(
                    [
                        form
                        for form in self.forms
                        if not (self.can_delete and self._should_delete_form(form))
                    ]
                )

    class TableauLignesLibresFormSet(TableauFormSet):
        indicator_type = "table"

        def __init__(self, *args, **kwargs):
            if kwargs.get("initial"):
                formset_initial = kwargs["initial"].get(self.id)
                formset_initial = formset_initial or []
            else:
                formset_initial = []
            formset_initial = self.add_auto_id_if_needed(formset_initial)
            kwargs["initial"] = formset_initial
            self.default_error_messages["too_few_forms"] = (
                "Le tableau doit contenir au moins une ligne."
            )
            kwargs["prefix"] = self.id
            super().__init__(*args, **kwargs)

        def add_auto_id_if_needed(self, formset_initial):
            if auto_id_field and (extra or len(formset_initial) < min_num):
                next_auto_id = (
                    1 if not formset_initial else formset_initial[-1][auto_id_field] + 1
                )
                extra_formset = [{auto_id_field: next_auto_id}]
                formset_initial = formset_initial + extra_formset
                self.extra = 0  # la nouvelle ligne sera ajoutée dans les données initiales, il ne faut donc PAS ajouter une ligne extra en plus
            return formset_initial

        @property
        def cleaned_data(self):
            super().cleaned_data
            # surcharge cleaned_data pour supprimer les valeurs des lignes supprimées
            # et retourner un dictionnaire comme un formulaire standard
            cleaned_data = {self.id: []}
            for form in self.forms:
                if form not in self.deleted_forms:
                    row = [
                        {
                            field_name: field_value
                            for field_name, field_value in form.cleaned_data.items()
                            if field_name != "DELETE"
                        }
                    ]
                    cleaned_data[self.id] = cleaned_data[self.id] + row
            return cleaned_data

    class TableauLignesFixesFormSet(TableauFormSet):
        indicator_type = "table_lignes_fixes"
        rows = calculated_rows

        def __init__(self, *args, **kwargs):
            if kwargs.get("initial"):
                formset_initial = kwargs["initial"].get(self.id)
                if formset_initial:
                    kwargs["initial"] = [
                        formset_initial.get(row["id"]) for row in self.rows
                    ]
                else:
                    kwargs["initial"] = [{} for row in self.rows]
            else:
                kwargs["initial"] = [{} for row in self.rows]
            kwargs["prefix"] = self.id
            super().__init__(*args, **kwargs)

        @property
        def cleaned_data(self):
            super().cleaned_data
            # surcharge cleaned_data pour retourner un dictionnaire de dictionnaires
            # chaque ligne est représentée par un dictionnaire
            # par exemple :
            # {
            #   declaration_durabilite: {
            #       changement_climatique: {pratiques: True, accessibles: True},
            #       pollution: {pratiques: True, accessibles: True, cibles: True},
            #       ...
            # }
            cleaned_data = {self.id: {row["id"]: {} for row in self.rows}}
            for index, form in enumerate(self.forms):
                cleaned_data[self.id][self.rows[index]["id"]] = form.cleaned_data
            return cleaned_data

    if field_type == "tableau":
        FormSet = forms.formset_factory(
            DsfrForm,
            formset=TableauLignesLibresFormSet,
            extra=extra,
            can_delete=True,
            min_num=min_num,
            validate_min=True,
        )
    else:  # "tableau_lignes_fixes"
        nb_lignes = len(calculated_rows)
        FormSet = forms.formset_factory(
            DsfrForm,
            formset=TableauLignesFixesFormSet,
            extra=0,
            min_num=nb_lignes,
            max_num=nb_lignes,
            validate_min=True,
            validate_max=True,
        )

    return FormSet


def calculate_auto_id_field(columns):
    for column in columns:
        if column["type"] == "auto_id":
            return column["id"]


THEMATIQUES_DURABILITE = {
    "changement_climatique": "Changement climatique",
    "pollution": "Pollution",
    "eau": "Eau et ressources aquatiques et marines",
    "biodiversite": "Biodiversité et écosystèmes",
    "economie_circulaire": "Économie circulaire et utilisation des ressources",
    "personnel": "Personnel propre à l'entreprise",
    "travailleurs": "Travailleurs dans la chaîne de valeur",
    "communautes": "Communautés affectées",
    "consommateurs": "Consommateurs et utilisateurs finaux",
    "conduite_affaires": "Conduite des affaires et lutte contre la corruption",
}


def calculate_rows(lignes, rapport_vsme):
    match lignes:
        case "PAYS":
            codes_pays = rapport_vsme.pays
            rows = [
                {"id": code_pays, "label": CODES_PAYS_ISO_3166_1[code_pays]}
                for code_pays in codes_pays
            ]
            return rows
        case "RISQUES_CLIMATIQUES":
            risques_climatiques = rapport_vsme.risques_climatiques
            rows = [
                {"id": str(risque["id"]), "label": risque["description"]}
                for risque in risques_climatiques
            ]
            return rows
        case "THEMATIQUES_DURABILITE":
            rows = [
                {"id": id, "label": label}
                for id, label in THEMATIQUES_DURABILITE.items()
            ]
            return rows
        case list():
            return lignes


def calculate_choices(choix, rapport_vsme):
    match choix:
        case "CHOIX_COMBUSTIBLE":
            choices = [
                (combustible, combustible) for combustible in COMBUSTIBLES.keys()
            ]
        case "CHOIX_PAYS":
            choices = CODES_PAYS_ISO_3166_1
        case "CHOIX_FORME_JURIDIQUE":
            choices = CATEGORIES_JURIDIQUES_NIVEAU_II
        case "CHOIX_NACE":
            choices = [(code, f"{code} - {nom}") for code, nom in CODES_NACE.items()]
        case "CHOIX_EXIGENCE_DE_PUBLICATION":
            choices = [
                (
                    exigence_de_publication.code,
                    f"{exigence_de_publication.code} - {exigence_de_publication.nom}",
                )
                for exigence_de_publication in rapport_vsme.exigences_de_publication_applicables()
            ]
        case "CHOIX_SITES":
            indicateur_sites = "B1-24-e-vii"
            try:
                sites = rapport_vsme.indicateurs.get(
                    schema_id=indicateur_sites
                ).data.get("sites", [])
                choices = (
                    (
                        site["id_site"],
                        f"{site['nom_site']} - {CODES_PAYS_ISO_3166_1[site['pays']]}",
                    )
                    for site in sites
                )
            except ObjectDoesNotExist:
                choices = ()
        case _:
            choices = ((choice["id"], choice["label"]) for choice in choix)
    return choices


def calculate_form_extra_validator(indicateur_schema_id):
    match indicateur_schema_id:
        case "C3-55":
            return plan_transition_climatique_validator
    return


def plan_transition_climatique_validator(form, cleaned_data):
    if cleaned_data["plan_transition_climatique"]:
        field_ids = [
            "description_plan_transition_climatique",
            "contribution_reduction_emissions_GES",
        ]
        for field_id in field_ids:
            if not cleaned_data.get(field_id):
                form.add_error(
                    field_id,
                    "Ce champ est obligatoire si l'entreprise dispose d'un plan de transition climatique.",
                )


def calculate_formset_extra_validators(field_id, rapport_vsme):
    match field_id:
        case "gestion_dechets":
            return [dechets_total_validator]
        case "effectifs_type_de_contrat" | "effectifs_genre" | "effectifs_pays":
            nombre_salaries = rapport_vsme.nombre_salaries or 0
            return [effectif_total_validator(nombre_salaries)]
        case "description_durabilite":
            thematiques_avec_pratiques = []
            thematiques_avec_cibles = []
            indicateur_declaration_durabilite = "B2-26"
            try:
                declaration_durabilite = rapport_vsme.indicateurs.get(
                    schema_id=indicateur_declaration_durabilite
                ).data.get("declaration_durabilite")
                if declaration_durabilite:
                    for thematique, data in declaration_durabilite.items():
                        if data.get("pratiques"):
                            thematiques_avec_pratiques.append(thematique)
                        if data.get("cibles"):
                            thematiques_avec_cibles.append(thematique)
                if thematiques_avec_pratiques or thematiques_avec_cibles:
                    return [
                        pratiques_et_cibles_validator(
                            thematiques_avec_pratiques,
                            thematiques_avec_cibles,
                        )
                    ]
            except ObjectDoesNotExist:
                pass
    return []


def dechets_total_validator(forms):
    for form in forms:
        total_dechets = form.cleaned_data.get("total_dechets")
        recyclage_ou_reutilisation = form.cleaned_data.get("recyclage_ou_reutilisation")
        elimines = form.cleaned_data.get("elimines")
        if (
            total_dechets is not None
            and recyclage_ou_reutilisation is not None
            and elimines is not None
        ):
            if total_dechets != recyclage_ou_reutilisation + elimines:
                form.add_error("total_dechets", "Total invalide")
                raise ValidationError(
                    "Le total des déchets produits doit être égal à la somme des déchets recyclés et éliminés"
                )


def effectif_total_validator(nombre_salaries_B1):
    def validator(forms):
        nombre_salaries_par_categorie = []
        for form in forms:
            nombre_salaries_par_categorie.append(form.cleaned_data["nombre_salaries"])
        nombre_salaries_total = sum(nombre_salaries_par_categorie)

        if nombre_salaries_total != nombre_salaries_B1:
            raise ValidationError(
                f"Le total du nombre de salariés doit être égal à celui indiqué dans l'indicateur de B1 : {nombre_salaries_B1}"
            )

    return validator


def pratiques_et_cibles_validator(
    thematiques_avec_pratiques, thematiques_durabilite_avec_cibles
):
    index_thematiques_avec_pratiques = []
    index_thematiques_avec_cibles = []
    for index, thematique in enumerate(THEMATIQUES_DURABILITE.keys()):
        if thematique in thematiques_avec_pratiques:
            index_thematiques_avec_pratiques.append(index)
        if thematique in thematiques_durabilite_avec_cibles:
            index_thematiques_avec_cibles.append(index)

    def validator(forms):
        error = False
        for index, form in enumerate(forms):
            if index in index_thematiques_avec_pratiques and not form.cleaned_data.get(
                "description_pratiques"
            ):
                error = True
                form.add_error("description_pratiques", "Description manquante")
            if index in index_thematiques_avec_cibles and not form.cleaned_data.get(
                "description_cibles"
            ):
                error = True
                form.add_error("description_cibles", "Description manquante")
        if error:
            raise ValidationError(
                "Certaines descriptions de pratiques et/ou de cibles sont manquantes"
            )

    return validator
