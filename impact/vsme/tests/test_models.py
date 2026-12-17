import copy
from decimal import Decimal

import pytest

from vsme.models import EXIGENCES_DE_PUBLICATION
from vsme.models import Indicateur
from vsme.models import RapportVSME


def test_nombre_decimal_dans_les_donnees_d_un_indicateur(rapport_vsme):
    indicateur_simple = rapport_vsme.indicateurs.create(
        schema_id="B1-24-e-v",
        data={
            "methode_comptabilisation": "ETP",
            "nombre_salaries": Decimal("42.5"),  # type nombre_decimal
        },
    )

    indicateur_simple.refresh_from_db()
    nb_salaries_encodé = indicateur_simple._data["nombre_salaries"]
    assert isinstance(nb_salaries_encodé, str)
    assert nb_salaries_encodé == "42.5"

    nb_salaries_décodé = indicateur_simple.data["nombre_salaries"]
    assert isinstance(nb_salaries_décodé, Decimal)
    assert nb_salaries_décodé == Decimal("42.5")

    indicateur_tableau = rapport_vsme.indicateurs.create(
        schema_id="B4-32-p1",
        data={
            "non_pertinent": False,
            "pollution_air": [
                {"polluant": "Anthracène", "unite": "kilos", "valeur": Decimal("11.0")},
            ],  # type tableau avec une colonne "valeur" de type nombre_decimal
        },
    )

    indicateur_tableau.refresh_from_db()
    valeur_encodée = indicateur_tableau._data["pollution_air"][0]["valeur"]
    assert isinstance(valeur_encodée, str)
    assert valeur_encodée == "11.0"

    valeur_décodée = indicateur_tableau.data["pollution_air"][0]["valeur"]
    assert isinstance(valeur_décodée, Decimal)
    assert valeur_décodée == Decimal("11.0")

    indicateur_tableau_lignes_fixes = rapport_vsme.indicateurs.create(
        schema_id="B8-39-a",
        data={
            "effectifs_type_de_contrat": {
                "contrat_permanent": {"nombre_salaries": Decimal("40.5")},
                "contrat_temporaire": {"nombre_salaries": Decimal("1.5")},
            },  # type tableau_lignes_fixes avec une colonne "nombre_salaries" de type nombre_decimal
        },
    )

    indicateur_tableau_lignes_fixes.refresh_from_db()
    nb_salaries_encodé = indicateur_tableau_lignes_fixes._data[
        "effectifs_type_de_contrat"
    ]["contrat_permanent"]["nombre_salaries"]
    assert isinstance(nb_salaries_encodé, str)
    assert nb_salaries_encodé == "40.5"

    nb_salaries_décodé = indicateur_tableau_lignes_fixes.data[
        "effectifs_type_de_contrat"
    ]["contrat_permanent"]["nombre_salaries"]
    assert isinstance(nb_salaries_décodé, Decimal)
    assert nb_salaries_décodé == Decimal("40.5")


def test_nombre_decimal_dans_les_données_non_stockees_d_un_indicateur(rapport_vsme):
    indicateur_nombre_decimal_non_stocké = rapport_vsme.indicateurs.create(
        schema_id="B3-29-p2",
        data={
            "consommation_energie_par_combustible": [
                {"type_combustible": "Biodiesel", "quantite": Decimal("10.4")},
            ],  # type tableau avec une colonne "densite" calculée de type nombre_decimal ajoutée au schema après l'enregistrement de premières données en prod
        },
    )

    indicateur_nombre_decimal_non_stocké.refresh_from_db()
    densité_encodée = indicateur_nombre_decimal_non_stocké._data[
        "consommation_energie_par_combustible"
    ][0].get("densite")
    assert not densité_encodée  # valeur non stockée

    densité_décodée = indicateur_nombre_decimal_non_stocké.data[
        "consommation_energie_par_combustible"
    ][0]["densite"]
    assert isinstance(densité_décodée, Decimal)
    assert densité_décodée == Decimal("0.85")


def test_donnees_calculees_ajoutees_dans_les_données_d_un_indicateur_à_la_lecture_mais_pas_en_ecriture(
    rapport_vsme,
):
    raw_data = {
        "consommation_energie_par_combustible": [
            {
                "type_combustible": "Anthracite",
                "quantite": "10",
            },
            {
                "type_combustible": "Gas/Diesel oil",
                "quantite": "103300",
            },
        ],
    }

    indicateur = rapport_vsme.indicateurs.create(
        schema_id="B3-29-p2", data=copy.deepcopy(raw_data)
    )

    assert indicateur._data == raw_data
    assert indicateur.data == {
        "consommation_energie_par_combustible": [
            {
                "type_combustible": "Anthracite",
                "etat_chimique": "solide",
                "etat_renouvelabilite": "non_renouvelable",
                "densite": "n/a",
                "NCV": Decimal("26.70"),
                "quantite": Decimal("10"),
                "unite": "t",
                "energie": Decimal("74.17"),
            },
            {
                "type_combustible": "Gas/Diesel oil",
                "etat_chimique": "liquide",
                "etat_renouvelabilite": "non_renouvelable",
                "densite": Decimal("0.84"),
                "NCV": Decimal("43.00"),
                "quantite": Decimal("103300"),
                "unite": "L",
                "energie": Decimal("1036.44"),
            },
        ],
        "consommation_combustible_par_type": {
            "consommation_energie": {
                "renouvelable": 0,
                "non_renouvelable": Decimal("1110.61"),
                "total": Decimal("1110.61"),
            }
        },
    }  # les données calculées sont ajoutées à la lecture
    assert indicateur._data == raw_data  # mais les données brutes restent inchangées


@pytest.mark.parametrize("indicateur_schema_id", ["C5-59", "C5-60"])
def test_applicabilité_indicateurs_C5_si_moins_de_50_salariés(
    indicateur_schema_id, rapport_vsme
):
    rapport_vsme.indicateurs.create(
        schema_id="B1-24-e-v",  # indicateur nombre salariés
        data={"methode_comptabilisation": "ETP", "nombre_salaries": 49},
    )
    rapport_vsme.choix_module = (
        rapport_vsme.CHOIX_MODULE_COMPLET  # définit la valeur de la propriété mise en cache choix_module
    )

    est_applicable, explication = rapport_vsme.indicateur_est_applicable(
        indicateur_schema_id
    )

    assert not est_applicable
    assert "est inférieur à 50" in explication

    rapport_vsme.choix_module = (
        rapport_vsme.CHOIX_MODULE_BASE  # modifie la valeur de la propriété mise en cache choix_module
    )

    est_applicable, explication = rapport_vsme.indicateur_est_applicable(
        indicateur_schema_id
    )

    assert not est_applicable
    assert "l'entreprise a sélectionné uniquement le module de base" in explication


@pytest.mark.parametrize("indicateur_schema_id", ["C5-59", "C5-60"])
def test_applicabilité_indicateurs_C5_si_50_salariés_ou_plus(
    indicateur_schema_id, rapport_vsme
):
    rapport_vsme.indicateurs.create(
        schema_id="B1-24-e-v",  # indicateur nombre salariés
        data={"methode_comptabilisation": "ETP", "nombre_salaries": 50},
    )
    rapport_vsme.choix_module = (
        rapport_vsme.CHOIX_MODULE_COMPLET  # définit la valeur de la propriété mise en cache choix_module
    )

    est_applicable, explication = rapport_vsme.indicateur_est_applicable(
        indicateur_schema_id
    )

    assert est_applicable

    rapport_vsme.choix_module = (
        rapport_vsme.CHOIX_MODULE_BASE  # modifie la valeur de la propriété mise en cache choix_module
    )

    est_applicable, explication = rapport_vsme.indicateur_est_applicable(
        indicateur_schema_id
    )

    assert not est_applicable
    assert "l'entreprise a sélectionné uniquement le module de base" in explication


@pytest.mark.parametrize(
    "nombre_salaries, est_volontaire", [(10, True), (11, False), (50, False)]
)
def test_taux_de_rotation_applicable_quel_que_soit_le_nombre_de_salariés(
    nombre_salaries, est_volontaire, rapport_vsme
):
    rapport_vsme.indicateurs.create(
        schema_id="B1-24-e-v",  # indicateur nombre salariés
        data={"methode_comptabilisation": "ETP", "nombre_salaries": nombre_salaries},
    )

    est_applicable, _ = rapport_vsme.indicateur_est_applicable("C5-40")

    assert est_applicable
    assert (
        rapport_vsme.indicateur_est_volontaire(Indicateur.get_schema("C5-40"))
        is est_volontaire
    )


def test_acces_au_schema_d_un_indicateur(rapport_vsme):
    indicateur = rapport_vsme.indicateurs.create(
        schema_id="B1-24-a",  # indicateur base
        data={"base_etablissement": "base"},
    )

    assert (
        indicateur.schema
        == Indicateur.get_schema("B1-24-a")
        == {
            "titre": "Base d’établissement",
            "description": "Indiquer si vous utilisez le module de base ou le module complet pour votre déclaration de la norme VS (ex-VSME).",
            "ancre": "choix_module",
            "champs": [
                {
                    "id": "choix_module",
                    "label": "Choix du module",
                    "type": "choix_unique",
                    "choix": [
                        {"id": "base", "label": "Module de base"},
                        {"id": "complet", "label": "Module complet"},
                    ],
                    "obligatoire": True,
                    "export_pptx": {"diapo": "B1-infos-generales", "shape": "B1-24-a"},
                }
            ],
            "export_xlsx": {"cellule": "A4"},
        }
    )


def test_rapport_vsme_vide_n_est_pas_complet(rapport_vsme):
    assert not rapport_vsme.est_complet


@pytest.mark.parametrize("pourcent, est_complet", [(99, False), (100, True)])
def test_rapport_vsme_est_complet_si_progression_a_100(
    pourcent, est_complet, rapport_vsme, mocker
):
    mocker.patch.object(
        RapportVSME,
        "progression",
        return_value={"total": 100, "complet": pourcent, "pourcent": pourcent},
    )

    assert rapport_vsme.est_complet is est_complet


@pytest.mark.parametrize(
    "nombre_salaries, est_volontaire", [(5, True), (10, True), (11, False)]
)
def test_indicateur_volontaire_si_10_salariés_ou_moins(
    nombre_salaries, est_volontaire, rapport_vsme
):
    rapport_vsme.indicateurs.create(
        schema_id="B1-24-e-v",  # indicateur nombre salariés
        data={"methode_comptabilisation": "ETP", "nombre_salaries": nombre_salaries},
    )

    assert (
        rapport_vsme.indicateur_est_volontaire(Indicateur.get_schema("C3-54-p1"))
        is est_volontaire
    )


def test_indicateur_non_volontaire_si_nombre_salariés_non_renseigné(rapport_vsme):
    assert not rapport_vsme.indicateur_est_volontaire(
        Indicateur.get_schema("C3-54-p1")
    )


def test_indicateur_non_volontaire_si_absent_de_la_liste(rapport_vsme):
    rapport_vsme.indicateurs.create(
        schema_id="B1-24-e-v",  # indicateur nombre salariés
        data={"methode_comptabilisation": "ETP", "nombre_salaries": 5},
    )

    assert not rapport_vsme.indicateur_est_volontaire(Indicateur.get_schema("C3-55"))


@pytest.mark.parametrize("nombre_salaries, total", [(10, 0), (11, 2)])
def test_indicateurs_volontaires_exclus_de_la_progression(
    nombre_salaries, total, rapport_vsme
):
    rapport_vsme.indicateurs.create(
        schema_id="B1-24-e-v",  # indicateur nombre salariés
        data={"methode_comptabilisation": "ETP", "nombre_salaries": nombre_salaries},
    )

    progression = rapport_vsme.progression_par_exigence(
        EXIGENCES_DE_PUBLICATION["B6"]  # B6-35 et B6-36 sont volontaires
    )

    assert progression["total"] == total
