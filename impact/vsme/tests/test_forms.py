import pytest

from vsme.forms.vsme import calculate_choices
from vsme.forms.vsme import create_multiform_from_schema

CHAMP_NOM = {
    "id": "nom",
    "label": "Nom",
    "type": "texte",
    "obligatoire": True,
}

CHAMP_AGE = {
    "id": "age",
    "label": "Âge",
    "type": "nombre_entier",
    "unité": "ans",
}

TABLEAU_EMPLOYES = {
    "id": "employes",
    "label": "Employés",
    "type": "tableau",
    "colonnes": [
        {
            "id": "nom_employe",
            "label": "Nom",
            "type": "texte",
            "obligatoire": True,
        },
        {
            "id": "fonction",
            "label": "Fonction",
            "type": "texte",
        },
    ],
    "obligatoire": True,
}


TABLEAU_REPARTITION_HOMME_FEMME = {
    "id": "repartition",
    "label": "Répartition par genre",
    "type": "tableau_lignes_fixes",
    "colonnes": [
        {
            "id": "nombre_heures_travaillees",
            "label": "Nombre d'heures travaillées",
            "type": "nombre_decimal",
        },
        {
            "id": "representation_conseil_administration",
            "label": "Est représenté au conseil d'administration",
            "type": "choix_binaire_radio",
        },
    ],
    "lignes": [
        {"id": "homme", "label": "Homme"},
        {"id": "femme", "label": "Femme"},
        {"id": "autre", "label": "Autre"},
    ],
}


@pytest.fixture
def indicateur_avec_champs_simples():
    return {
        "schema_id": "TEST-1",
        "titre": "Test simple",
        "description": "Description test",
        "ancre": "test",
        "champs": [CHAMP_NOM, CHAMP_AGE],
    }


@pytest.fixture
def indicateur_avec_tableau():
    return {
        "schema_id": "TEST-2",
        "titre": "Test tableau",
        "description": "Description test",
        "ancre": "test",
        "champs": [TABLEAU_EMPLOYES],
    }


@pytest.fixture
def indicateur_si_pertinent():
    return {
        "schema_id": "TEST-3",
        "titre": "Test si pertinent",
        "description": "Description test",
        "ancre": "test",
        "si_pertinent": True,
        "champs": [CHAMP_NOM, CHAMP_AGE],
    }


@pytest.fixture
def indicateur_champs_et_tableau():
    return {
        "schema_id": "TEST-4",
        "titre": "Test champs + tableau",
        "description": "Description test",
        "ancre": "test",
        "champs": [
            CHAMP_NOM,
            TABLEAU_EMPLOYES,
            {
                "id": "commentaire",
                "label": "Commentaire",
                "type": "texte",
            },
        ],
    }


@pytest.fixture
def indicateur_si_pertinent_avec_champ_calcule():
    return {
        "schema_id": "TEST-CALC",
        "titre": "Test champ calculé",
        "description": "Description test",
        "champs": [
            CHAMP_NOM,
            {
                "id": "pourcentage",
                "label": "Pourcentage",
                "type": "nombre_decimal",
                "calculé": True,
            },
        ],
        "si_pertinent": True,
    }


@pytest.fixture
def indicateur_avec_tableau_lignes_fixes():
    return {
        "schema_id": "TEST-5",
        "titre": "Test tableau lignes fixes",
        "description": "Description test",
        "ancre": "test",
        "champs": [TABLEAU_REPARTITION_HOMME_FEMME],
    }


def test_create_multiform_from_schema_avec_champs_simples(
    indicateur_avec_champs_simples, rapport_vsme
):
    multiform_class = create_multiform_from_schema(
        indicateur_avec_champs_simples, rapport_vsme
    )

    assert multiform_class.Forms
    assert len(multiform_class.Forms) == 1
    form = multiform_class.Forms[0]
    assert "nom" in form.base_fields
    assert "age" in form.base_fields


def test_create_multiform_from_schema_avec_tableau(
    indicateur_avec_tableau, rapport_vsme
):
    multiform_class = create_multiform_from_schema(
        indicateur_avec_tableau, rapport_vsme
    )

    assert multiform_class.Forms
    assert len(multiform_class.Forms) == 1
    formset = multiform_class.Forms[0]
    assert formset.id == "employes"


def test_create_multiform_from_schema_si_pertinent(
    indicateur_si_pertinent, rapport_vsme
):
    multiform_class = create_multiform_from_schema(
        indicateur_si_pertinent, rapport_vsme
    )

    assert multiform_class.si_pertinent is True
    assert len(multiform_class.Forms) == 1
    form = multiform_class.Forms[0]
    assert "non_pertinent" in form.base_fields
    assert "nom" in form.base_fields
    assert "age" in form.base_fields


def test_multiform_validation_champs_simples(
    indicateur_avec_champs_simples, rapport_vsme
):
    multiform_class = create_multiform_from_schema(
        indicateur_avec_champs_simples, rapport_vsme
    )
    multiform = multiform_class({"nom": "Alice", "age": 30})

    assert multiform.is_valid()
    assert multiform.cleaned_data["nom"] == "Alice"
    assert multiform.cleaned_data["age"] == 30


def test_multiform_validation_champ_obligatoire_manquant(
    indicateur_avec_champs_simples, rapport_vsme
):
    multiform_class = create_multiform_from_schema(
        indicateur_avec_champs_simples, rapport_vsme
    )
    multiform = multiform_class({"age": 30})

    assert not multiform.is_valid()
    assert "Ce champ est obligatoire." in multiform.forms[0].errors["nom"]


def test_multiform_validation_tableau(indicateur_avec_tableau, rapport_vsme):
    multiform_class = create_multiform_from_schema(
        indicateur_avec_tableau, rapport_vsme
    )
    data = {
        "employes-TOTAL_FORMS": "1",
        "employes-INITIAL_FORMS": "0",
        "employes-0-nom_employe": "Alice",
        "employes-0-fonction": "Présidente",
    }
    multiform = multiform_class(data)

    assert multiform.is_valid()
    assert len(multiform.cleaned_data["employes"]) == 1
    assert multiform.cleaned_data["employes"][0] == {
        "nom_employe": "Alice",
        "fonction": "Présidente",
    }


def test_champ_texte_sans_attribut_maxlength(indicateur_avec_tableau, rapport_vsme):
    multiform_class = create_multiform_from_schema(
        indicateur_avec_tableau, rapport_vsme
    )
    data = {
        "employes-TOTAL_FORMS": "1",
        "employes-INITIAL_FORMS": "0",
        "employes-0-nom_employe": "Alice",
    }
    multiform = multiform_class(data)

    assert multiform.is_valid()
    assert "maxlength" not in str(multiform.forms[0].forms[0]["fonction"])


def test_multiform_tableau_texte_trop_long_invalide(
    indicateur_avec_tableau, rapport_vsme
):
    multiform_class = create_multiform_from_schema(
        indicateur_avec_tableau, rapport_vsme
    )
    data = {
        "employes-TOTAL_FORMS": "1",
        "employes-INITIAL_FORMS": "0",
        "employes-0-nom_employe": "Alice",
        "employes-0-fonction": "a" * 401,
    }
    multiform = multiform_class(data)

    assert not multiform.is_valid()
    assert multiform.forms[0].forms[0].errors["fonction"] == [
        "Assurez-vous que cette valeur comporte au plus 400 caractères (actuellement 401)."
    ]


def test_multiform_tableau_suppression_ligne(indicateur_avec_tableau, rapport_vsme):
    multiform_class = create_multiform_from_schema(
        indicateur_avec_tableau, rapport_vsme
    )
    data = {
        "employes-TOTAL_FORMS": "3",
        "employes-INITIAL_FORMS": "2",
        "employes-0-nom_employe": "Alice",
        "employes-0-fonction": "Présidente",
        "employes-1-nom_employe": "Bob",
        "employes-1-fonction": "Associé",
        "employes-1-DELETE": "on",
        "employes-2-nom_employe": "Charlie",
        "employes-2-fonction": "Responsable RSE",
    }
    multiform = multiform_class(data)

    assert multiform.is_valid()
    assert len(multiform.cleaned_data["employes"]) == 2
    employes = multiform.cleaned_data["employes"]
    assert employes[0] == {"nom_employe": "Alice", "fonction": "Présidente"}
    assert employes[1] == {"nom_employe": "Charlie", "fonction": "Responsable RSE"}


def test_multiform_tableau_minimum_une_ligne_requise(
    indicateur_avec_tableau, rapport_vsme
):
    multiform_class = create_multiform_from_schema(
        indicateur_avec_tableau, rapport_vsme
    )
    data = {
        "form-TOTAL_FORMS": "0",
        "form-INITIAL_FORMS": "0",
    }
    multiform = multiform_class(data)

    assert not multiform.is_valid()
    assert (
        "Le tableau doit contenir au moins une ligne."
        in multiform.forms[0].non_form_errors()
    )


def test_multiform_champs_avant_et_apres_tableau(
    indicateur_champs_et_tableau, rapport_vsme
):
    multiform_class = create_multiform_from_schema(
        indicateur_champs_et_tableau, rapport_vsme
    )

    assert len(multiform_class.Forms) == 3
    form_avant = multiform_class.Forms[0]
    formset = multiform_class.Forms[1]
    form_apres = multiform_class.Forms[2]

    assert "nom" in form_avant.base_fields
    assert formset.id == "employes"
    assert "commentaire" in form_apres.base_fields


def test_multiform_champs_et_tableau_validation(
    indicateur_champs_et_tableau, rapport_vsme
):
    multiform_class = create_multiform_from_schema(
        indicateur_champs_et_tableau, rapport_vsme
    )
    data = {
        "nom": "Alice",
        "employes-TOTAL_FORMS": "1",
        "employes-INITIAL_FORMS": "0",
        "employes-0-nom_employe": "Charlie",
        "employes-0-fonction": "Responsable RSE",
        "commentaire": "Test",
    }
    multiform = multiform_class(data)

    assert multiform.is_valid()
    assert multiform.cleaned_data["nom"] == "Alice"
    assert multiform.cleaned_data["employes"][0]["nom_employe"] == "Charlie"
    assert multiform.cleaned_data["commentaire"] == "Test"


def test_multiform_si_pertinent_non_pertinent_desactive_champs(
    indicateur_si_pertinent, rapport_vsme
):
    multiform_class = create_multiform_from_schema(
        indicateur_si_pertinent, rapport_vsme
    )
    data = {"non_pertinent": True}
    multiform = multiform_class(data)

    assert multiform.forms[0].fields["nom"].disabled
    assert not multiform.forms[0].fields["nom"].required
    assert multiform.forms[0].fields["age"].disabled
    assert not multiform.forms[0].fields["age"].required
    assert multiform.forms[0].fields["non_pertinent"].disabled is False
    assert not multiform.forms[0].fields["non_pertinent"].required


def test_multiform_si_pertinent_validation_sans_non_pertinent(
    indicateur_si_pertinent, rapport_vsme
):
    multiform_class = create_multiform_from_schema(
        indicateur_si_pertinent, rapport_vsme
    )
    data = {"non_pertinent": False}
    multiform = multiform_class(data)

    assert not multiform.is_valid()
    assert "Ce champ est obligatoire." in multiform.forms[0].errors["nom"]
    assert "age" not in multiform.forms[0].errors


def test_multiform_si_pertinent_validation_valeur_0(
    indicateur_si_pertinent, rapport_vsme
):
    multiform_class = create_multiform_from_schema(
        indicateur_si_pertinent, rapport_vsme
    )
    data = {
        "non_pertinent": False,
        "nom": "Alice",
        "age": 0,
    }
    multiform = multiform_class(data)

    assert multiform.is_valid()
    assert multiform.cleaned_data["age"] == 0


def test_multiform_si_pertinent_validation_avec_non_pertinent(
    indicateur_si_pertinent, rapport_vsme
):
    multiform_class = create_multiform_from_schema(
        indicateur_si_pertinent, rapport_vsme
    )
    data = {"non_pertinent": True}
    multiform = multiform_class(data)

    assert multiform.is_valid()
    assert multiform.cleaned_data["non_pertinent"] is True
    assert not multiform.cleaned_data["nom"]
    assert not multiform.cleaned_data["age"]


def test_multiform_non_pertinent_champ_calculé_ne_provoque_pas_erreur_validation(
    indicateur_si_pertinent_avec_champ_calcule, rapport_vsme
):
    # Reproduit en particulier le scénario suivant :
    # Des données ont été enregistrées. Quand le champ est calculé, il est remplit avec une valeur non numérique qui ne correspond pas au type de champ (ici texte "n/a"), et cette valeur est passée en valeur initiale au formulaire.
    # Lorsque l'utilisateur coche la case non pertinent tous les champs sont désactivés, y compris le champ calculé, et Django valide alors sa valeur initiale qui ne doit pas provoquer d'erreur.
    # Un champ calculé ne doit jamais provoquer d'erreur de validation.

    multiform_class = create_multiform_from_schema(
        indicateur_si_pertinent_avec_champ_calcule, rapport_vsme
    )
    initial = {"pourcentage": "n/a"}
    data = {"non_pertinent": True}
    multiform = multiform_class(data, initial=initial)

    assert multiform.is_valid()
    assert multiform.cleaned_data["non_pertinent"] is True
    assert multiform.cleaned_data["pourcentage"] is None


def test_multiform_si_pertinent_label_personnalisé(
    indicateur_si_pertinent, rapport_vsme
):
    multiform_class = create_multiform_from_schema(
        indicateur_si_pertinent, rapport_vsme
    )

    assert (
        multiform_class.Forms[0].base_fields["non_pertinent"].label == "Non pertinent"
    )

    indicateur_si_pertinent_personnalise = indicateur_si_pertinent.copy()
    indicateur_si_pertinent_personnalise["si_pertinent"] = (
        "Cochez cette case si vous en avez envie"
    )

    multiform_class = create_multiform_from_schema(
        indicateur_si_pertinent_personnalise, rapport_vsme
    )

    assert (
        multiform_class.Forms[0].base_fields["non_pertinent"].label
        == "Cochez cette case si vous en avez envie"
    )


def test_multiform_tableau_lignes_fixes_validation(
    indicateur_avec_tableau_lignes_fixes,
    rapport_vsme,
):
    multiform_class = create_multiform_from_schema(
        indicateur_avec_tableau_lignes_fixes, rapport_vsme
    )
    data = {
        "repartition-TOTAL_FORMS": "3",
        "repartition-INITIAL_FORMS": "0",
        "repartition-0-nombre_heures_travaillees": "10",
        "repartition-0-representation_conseil_administration": True,
        "repartition-1-nombre_heures_travaillees": "5",
        "repartition-1-representation_conseil_administration": True,
        "repartition-2-nombre_heures_travaillees": "2",
        "repartition-2-representation_conseil_administration": False,
    }
    multiform = multiform_class(data)

    assert multiform.is_valid()
    assert multiform.cleaned_data["repartition"] == {
        "homme": {
            "nombre_heures_travaillees": 10,
            "representation_conseil_administration": True,
        },
        "femme": {
            "nombre_heures_travaillees": 5,
            "representation_conseil_administration": True,
        },
        "autre": {
            "nombre_heures_travaillees": 2,
            "representation_conseil_administration": False,
        },
    }


def test_multiform_tableau_lignes_fixes_suppression_ligne_impossible(
    indicateur_avec_tableau_lignes_fixes,
    rapport_vsme,
):
    multiform_class = create_multiform_from_schema(
        indicateur_avec_tableau_lignes_fixes, rapport_vsme
    )
    data = {
        "repartition-TOTAL_FORMS": "3",
        "repartition-INITIAL_FORMS": "0",
        "repartition-0-nombre_heures_travaillees": "10",
        "repartition-0-representation_conseil_administration": True,
        "repartition-1-nombre_heures_travaillees": "5",
        "repartition-1-representation_conseil_administration": True,
        "repartition-2-nombre_heures_travaillees": "2",
        "repartition-2-representation_conseil_administration": False,
        "repartition-2-DELETE": "on",
    }
    multiform = multiform_class(data)

    assert multiform.is_valid()
    assert multiform.cleaned_data["repartition"]["autre"] == {
        "nombre_heures_travaillees": 2,
        "representation_conseil_administration": False,
    }


def test_multiform_tableau_lignes_fixes_vide_invalide(
    indicateur_avec_tableau_lignes_fixes,
    rapport_vsme,
):
    multiform_class = create_multiform_from_schema(
        indicateur_avec_tableau_lignes_fixes, rapport_vsme
    )
    data = {
        "form-TOTAL_FORMS": "3",
        "form-INITIAL_FORMS": "0",
    }
    multiform = multiform_class(data)

    assert not multiform.is_valid()


def test_multiform_champ_avec_valeur_par_défaut(rapport_vsme):
    CHAMP_AVEC_VALEUR_PAR_DEFAUT = {
        "id": "chiffre_affaires_tabac",
        "label": "Chiffre d’affaires issu des armes controversées",
        "type": "nombre_entier",
        "défaut": 0,
        "unité": "ans",
        "obligatoire": True,
    }
    indicateur_schema = {
        "schema_id": "TEST-1",
        "titre": "Test simple",
        "description": "Description test",
        "ancre": "test",
        "champs": [CHAMP_AVEC_VALEUR_PAR_DEFAUT],
    }

    multiform_class = create_multiform_from_schema(indicateur_schema, rapport_vsme)

    Form = multiform_class.Forms[0]
    assert Form.base_fields["chiffre_affaires_tabac"].initial == 0
    assert Form.base_fields["chiffre_affaires_tabac"].required


def test_choix_sites_affiche_le_nom_du_site_et_le_pays(rapport_vsme):
    rapport_vsme.indicateurs.create(
        schema_id="B1-24-e-vii",
        data={
            "sites": [
                {"id_site": 1, "nom_site": "Usine", "pays": "ALB"},
                {"id_site": 2, "nom_site": "Bureaux", "pays": "FRA"},
            ]
        },
    )

    choix = calculate_choices("CHOIX_SITES", rapport_vsme)

    assert list(choix) == [(1, "Usine - ALBANIE"), (2, "Bureaux - FRANCE")]
