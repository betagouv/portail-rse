from decimal import Decimal
from io import BytesIO

from django.urls import reverse
from openpyxl import load_workbook

from vsme.models import Indicateur
from vsme.models import RapportVSME


def test_telechargement_d_un_rapport_vsme_au_format_xlsx_B1_intégralement_rempli(
    client, entreprise_factory, alice
):
    entreprise = entreprise_factory(utilisateur=alice)
    rapport_vsme = RapportVSME.objects.create(entreprise=entreprise, annee=2025)
    Indicateur.objects.create(
        rapport_vsme=rapport_vsme,
        schema_id="B1-24-a",
        data={"choix_module": rapport_vsme.CHOIX_MODULE_COMPLET},
    )
    Indicateur.objects.create(
        rapport_vsme=rapport_vsme,
        schema_id="B1-24-b",
        data={"non_pertinent": False, "omission_informations": ["B6", "B8"]},
    )
    Indicateur.objects.create(
        rapport_vsme=rapport_vsme,
        schema_id="B1-24-c",
        data={"type_perimetre": "consolidee"},
    )
    Indicateur.objects.create(
        rapport_vsme=rapport_vsme,
        schema_id="B1-24-d",
        data={
            "filiales": [
                {
                    "denomination_filiale": "filiale 1",
                    "adresse": "adresse 1",
                    "pays": "FRA",
                    "code_postal": "33000",
                    "commentaire": "commentaire F1",
                },
                {
                    "denomination_filiale": "filiale 2",
                    "adresse": "adresse 2",
                    "pays": "DEU",
                    "code_postal": "42000",
                    "commentaire": "commentaire F2",
                },
            ]
        },
    )
    Indicateur.objects.create(
        rapport_vsme=rapport_vsme,
        schema_id="B1-24-e-i",
        data={"forme_juridique": "54", "coopérative": True},
    )
    Indicateur.objects.create(
        rapport_vsme=rapport_vsme,
        schema_id="B1-24-e-ii",
        data={"nace": ["01.12", "01.16"]},
    )
    Indicateur.objects.create(
        rapport_vsme=rapport_vsme,
        schema_id="B1-24-e-iii",
        data={"bilan": 54321},
    )
    Indicateur.objects.create(
        rapport_vsme=rapport_vsme,
        schema_id="B1-24-e-iv",
        data={"chiffre_affaires": 98765},
    )
    Indicateur.objects.create(
        rapport_vsme=rapport_vsme,
        schema_id="B1-24-e-v",
        data={"methode_comptabilisation": "ETP", "nombre_salaries": 42.0},
    )
    Indicateur.objects.create(
        rapport_vsme=rapport_vsme,
        schema_id="B1-24-e-vi",
        data={"pays": ["DEU", "FRA"]},
    )
    Indicateur.objects.create(
        rapport_vsme=rapport_vsme,
        schema_id="B1-24-e-vii",
        data={
            "sites": [
                {
                    "id_site": 1,
                    "nom_site": "site 1",
                    "adresse": "adresse site 1",
                    "code_postal": "75000",
                    "ville": "Paris",
                    "pays": "FRA",
                    "geolocalisation": "[2.294381,48.858099]",
                },
                {
                    "id_site": 2,
                    "nom_site": "site 2",
                    "adresse": "adresse site 2",
                    "code_postal": "12345",
                    "ville": "Berlin",
                    "pays": "DEU",
                    "geolocalisation": "[3,3]",
                },
            ]
        },
    )
    Indicateur.objects.create(
        rapport_vsme=rapport_vsme,
        schema_id="B1-25",
        data={
            "non_pertinent": False,
            "certifications": [
                {
                    "nom_certification": "label",
                    "emetteur": "émetteur 1",
                    "date_obtention": "2000-12-12",
                    "score": "10/20",
                    "commentaire": "un commentaire",
                },
                {
                    "nom_certification": "certif",
                    "emetteur": "émetteur 2",
                    "date_obtention": "2020-04-05",
                    "score": "bon",
                    "commentaire": "",
                },
            ],
        },
    )
    client.force_login(alice)

    response = client.get(f"/vsme/{rapport_vsme.id}/export/xlsx")

    assert response["Content-Disposition"] == "filename=vsme.xlsx"
    assert (
        response["content-type"]
        == "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    )
    workbook = load_workbook(filename=BytesIO(response.content))
    onglet = workbook["B1"]
    assert onglet["A4"].value == "Module complet"
    assert onglet["B4"].value == "B6 - Eau"
    assert onglet["B5"].value == "B8 - Personnel : caractéristiques générales"
    assert onglet["D4"].value == "Base consolidée"
    assert onglet["E4"].value == "filiale 1"
    assert onglet["F4"].value == "adresse 1"
    assert onglet["G4"].value == "FRANCE"
    assert onglet["H4"].value == "33000"
    assert onglet["I4"].value == "commentaire F1"
    assert onglet["E5"].value == "filiale 2"
    assert onglet["F5"].value == "adresse 2"
    assert onglet["G5"].value == "ALLEMAGNE"
    assert onglet["H5"].value == "42000"
    assert onglet["I5"].value == "commentaire F2"
    assert onglet["J4"].value == "Société à responsabilité limitée (SARL)"
    assert onglet["K4"].value == "OUI"
    assert onglet["L4"].value == "Culture du riz"
    assert onglet["L5"].value == "Culture de plantes à fibres"
    assert onglet["M4"].value == 54321
    assert onglet["N4"].value == 98765
    assert onglet["O4"].value == "Équivalents temps plein (ETP)"
    assert onglet["P4"].value == 42.0
    assert onglet["Q4"].value == "ALLEMAGNE"
    assert onglet["Q5"].value == "FRANCE"
    assert onglet["R4"].value == 1
    assert onglet["S4"].value == "site 1"
    assert onglet["T4"].value == "adresse site 1"
    assert onglet["U4"].value == "75000"
    assert onglet["V4"].value == "Paris"
    assert onglet["W4"].value == "FRANCE"
    assert onglet["X4"].value == "[2.294381,48.858099]"
    assert onglet["R5"].value == 2
    assert onglet["S5"].value == "site 2"
    assert onglet["T5"].value == "adresse site 2"
    assert onglet["U5"].value == "12345"
    assert onglet["V5"].value == "Berlin"
    assert onglet["W5"].value == "ALLEMAGNE"
    assert onglet["X5"].value == "[3,3]"
    assert onglet["Y4"].value == "label"
    assert onglet["Z4"].value == "émetteur 1"
    assert onglet["AA4"].value == "2000-12-12"
    assert onglet["AB4"].value == "10/20"
    assert onglet["AC4"].value == "un commentaire"
    assert onglet["Y5"].value == "certif"
    assert onglet["Z5"].value == "émetteur 2"
    assert onglet["AA5"].value == "2020-04-05"
    assert onglet["AB5"].value == "bon"
    assert not onglet["AC5"].value


def test_telechargement_d_un_rapport_vsme_au_format_xlsx_B1_avec_indicateurs_non_pertinents(
    client, entreprise_factory, alice
):
    entreprise = entreprise_factory(utilisateur=alice)
    rapport_vsme = RapportVSME.objects.create(entreprise=entreprise, annee=2025)
    Indicateur.objects.create(
        rapport_vsme=rapport_vsme,
        schema_id="B1-24-b",
        data={"non_pertinent": True, "omission_informations": ["B6", "B8"]},
    )
    Indicateur.objects.create(
        rapport_vsme=rapport_vsme,
        schema_id="B1-25",
        data={"non_pertinent": True, "certifications": []},
    )
    client.force_login(alice)

    response = client.get(f"/vsme/{rapport_vsme.id}/export/xlsx")

    assert response["Content-Disposition"] == "filename=vsme.xlsx"
    assert (
        response["content-type"]
        == "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    )
    workbook = load_workbook(filename=BytesIO(response.content))
    onglet = workbook["B1"]
    assert not onglet["B4"].value
    assert not onglet["U4"].value
    assert not onglet["V4"].value
    assert not onglet["W4"].value
    assert not onglet["X4"].value
    assert not onglet["Y4"].value


def test_telechargement_d_un_rapport_vsme_au_format_xlsx_B2(
    client, rapport_vsme, alice
):
    rapport_vsme.indicateurs.create(
        rapport_vsme=rapport_vsme,
        schema_id="B2-26-p1",
        data={"non_pertinent": False, "participation_gouvernance": "PARTICIPATION"},
    )
    rapport_vsme.indicateurs.create(
        rapport_vsme=rapport_vsme,
        schema_id="B2-26-p2",
        data={"non_pertinent": False, "investissement_economie_sociale": 222},
    )
    rapport_vsme.indicateurs.create(
        rapport_vsme=rapport_vsme,
        schema_id="B2-26-p3",
        data={"non_pertinent": False, "limites_distribution_profits": "LIMITES"},
    )
    # Active les indicateurs spécifiques aux coopératives B2-26-p1 B2-26-p2 et B2-26-p3
    rapport_vsme.indicateurs.create(
        rapport_vsme=rapport_vsme,
        schema_id="B1-24-e-i",
        data={"forme_juridique": "54", "coopérative": True},
    )

    rapport_vsme.indicateurs.create(
        rapport_vsme=rapport_vsme,
        schema_id="B2-26",
        data={
            "declaration_durabilite": {
                "changement_climatique": {
                    "pratiques": True,
                    "accessibles": True,
                    "cibles": False,
                },
                "pollution": {
                    "pratiques": False,
                    "accessibles": False,
                    "cibles": False,
                },
                "eau": {"pratiques": False, "accessibles": False, "cibles": True},
                "biodiversite": {
                    "pratiques": False,
                    "accessibles": False,
                    "cibles": False,
                },
                "economie_circulaire": {
                    "pratiques": False,
                    "accessibles": False,
                    "cibles": False,
                },
                "personnel": {
                    "pratiques": False,
                    "accessibles": False,
                    "cibles": False,
                },
                "travailleurs": {
                    "pratiques": False,
                    "accessibles": False,
                    "cibles": False,
                },
                "communautes": {
                    "pratiques": False,
                    "accessibles": False,
                    "cibles": False,
                },
                "consommateurs": {
                    "pratiques": False,
                    "accessibles": False,
                    "cibles": False,
                },
                "conduite_affaires": {
                    "pratiques": False,
                    "accessibles": True,
                    "cibles": True,
                },
            }
        },
    )
    client.force_login(alice)

    response = client.get(f"/vsme/{rapport_vsme.id}/export/xlsx")

    assert response["Content-Disposition"] == "filename=vsme.xlsx"
    assert (
        response["content-type"]
        == "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    )
    workbook = load_workbook(filename=BytesIO(response.content))
    onglet_b2 = workbook["B2"]
    assert onglet_b2["E4"].value == "PARTICIPATION"
    assert onglet_b2["F4"].value == 222
    assert onglet_b2["G4"].value == "LIMITES"
    assert onglet_b2["B5"].value == "OUI"
    assert onglet_b2["C5"].value == "OUI"
    assert onglet_b2["D5"].value == "NON"
    assert onglet_b2["B14"].value == "NON"
    assert onglet_b2["C14"].value == "OUI"
    assert onglet_b2["D14"].value == "OUI"


def test_telechargement_d_un_rapport_vsme_au_format_xlsx_B2_avec_indicateurs_non_applicables(
    client, rapport_vsme, alice
):
    rapport_vsme.indicateurs.create(
        rapport_vsme=rapport_vsme,
        schema_id="B2-26-p1",
        data={"non_pertinent": False, "participation_gouvernance": "PARTICIPATION"},
    )
    rapport_vsme.indicateurs.create(
        rapport_vsme=rapport_vsme,
        schema_id="B2-26-p2",
        data={"non_pertinent": False, "investissement_economie_sociale": 222},
    )
    rapport_vsme.indicateurs.create(
        rapport_vsme=rapport_vsme,
        schema_id="B2-26-p3",
        data={"non_pertinent": False, "limites_distribution_profits": "LIMITES"},
    )
    # Désactive les indicateurs spécifiques aux coopératives B2-26-p1 B2-26-p2 et B2-26-p3
    rapport_vsme.indicateurs.create(
        rapport_vsme=rapport_vsme,
        schema_id="B1-24-e-i",
        data={"forme_juridique": "54", "coopérative": False},
    )

    rapport_vsme.indicateurs.create(
        schema_id="B2-26",
        data={
            "declaration_durabilite": {
                "changement_climatique": {
                    "pratiques": True,
                    "accessibles": True,
                    "cibles": False,
                },
                "pollution": {
                    "pratiques": False,
                    "accessibles": False,
                    "cibles": False,
                },
                "eau": {"pratiques": False, "accessibles": False, "cibles": True},
                "biodiversite": {
                    "pratiques": False,
                    "accessibles": False,
                    "cibles": False,
                },
                "economie_circulaire": {
                    "pratiques": False,
                    "accessibles": False,
                    "cibles": False,
                },
                "personnel": {
                    "pratiques": False,
                    "accessibles": False,
                    "cibles": False,
                },
                "travailleurs": {
                    "pratiques": False,
                    "accessibles": False,
                    "cibles": False,
                },
                "communautes": {
                    "pratiques": False,
                    "accessibles": False,
                    "cibles": False,
                },
                "consommateurs": {
                    "pratiques": False,
                    "accessibles": False,
                    "cibles": False,
                },
                "conduite_affaires": {
                    "pratiques": False,
                    "accessibles": True,
                    "cibles": True,
                },
            }
        },
    )
    client.force_login(alice)

    response = client.get(f"/vsme/{rapport_vsme.id}/export/xlsx")

    workbook = load_workbook(filename=BytesIO(response.content))
    onglet_b2 = workbook["B2"]
    assert not onglet_b2["E4"].value
    assert not onglet_b2["F4"].value
    assert not onglet_b2["G4"].value
    assert onglet_b2["B5"].value == "OUI"
    assert onglet_b2["C5"].value == "OUI"
    assert onglet_b2["D5"].value == "NON"
    assert onglet_b2["B14"].value == "NON"
    assert onglet_b2["C14"].value == "OUI"
    assert onglet_b2["D14"].value == "OUI"


def test_telechargement_d_un_rapport_vsme_au_format_xlsx_B4(
    client, entreprise_factory, alice
):
    entreprise = entreprise_factory(utilisateur=alice)
    rapport_vsme = RapportVSME.objects.create(entreprise=entreprise, annee=2025)
    Indicateur.objects.create(
        rapport_vsme=rapport_vsme,
        schema_id="B4-32-p1",
        data={
            "non_pertinent": False,
            "pollution_air": [
                {"polluant": "Anthracène", "unite": "kilos", "valeur": 11.0},
                {"polluant": "Autre", "unite": "tonnes", "valeur": 22.0},
            ],
        },
    )
    Indicateur.objects.create(
        rapport_vsme=rapport_vsme,
        schema_id="B4-32-p2",
        data={
            "non_pertinent": False,
            "pollution_eau": [
                {"polluant": "Chlorfenvinphos", "unite": "tonnes", "valeur": 33.0},
                {"polluant": "Chlorure de vinyle", "unite": "kilos", "valeur": 44.0},
            ],
        },
    )
    Indicateur.objects.create(
        rapport_vsme=rapport_vsme,
        schema_id="B4-32-p3",
        data={
            "non_pertinent": False,
            "pollution_sols": [
                {"polluant": "Alachlore", "unite": "kilos", "valeur": 55.0},
                {"polluant": "divers", "unite": "tonnes", "valeur": 66.0},
            ],
        },
    )
    client.force_login(alice)

    response = client.get(f"/vsme/{rapport_vsme.id}/export/xlsx")

    assert response["Content-Disposition"] == "filename=vsme.xlsx"
    assert (
        response["content-type"]
        == "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    )
    workbook = load_workbook(filename=BytesIO(response.content))
    onglet = workbook["B4"]
    assert onglet["A4"].value == "Anthracène"
    assert onglet["B4"].value == "kg"
    assert onglet["C4"].value == 11
    assert onglet["A5"].value == "Autre"
    assert onglet["B5"].value == "tonnes"
    assert onglet["C5"].value == 22
    assert onglet["D4"].value == "Chlorfenvinphos"
    assert onglet["E4"].value == "tonnes"
    assert onglet["F4"].value == 33
    assert onglet["D5"].value == "Chlorure de vinyle"
    assert onglet["E5"].value == "kg"
    assert onglet["F5"].value == 44
    assert onglet["G4"].value == "Alachlore"
    assert onglet["H4"].value == "kg"
    assert onglet["I4"].value == 55
    assert onglet["G5"].value == "divers"
    assert onglet["H5"].value == "tonnes"
    assert onglet["I5"].value == 66


def test_telechargement_d_un_rapport_vsme_au_format_xlsx_B5(
    client, entreprise_factory, alice
):
    entreprise = entreprise_factory(utilisateur=alice)
    rapport_vsme = RapportVSME.objects.create(entreprise=entreprise, annee=2025)
    Indicateur.objects.create(
        rapport_vsme=rapport_vsme,
        schema_id="B1-24-e-vii",
        data={
            "sites": [
                {
                    "id_site": 1,
                    "nom_site": "Usine",
                    "adresse": "adresse",
                    "code_postal": "33000",
                    "ville": "Bordeaux",
                    "pays": "FRA",
                    "geolocalisation": "[2.294381,48.858099]",
                }
            ]
        },
    )
    Indicateur.objects.create(
        rapport_vsme=rapport_vsme,
        schema_id="B5-33",
        data={
            "non_pertinent": False,
            "sites_zones_sensibles": [
                {
                    "id_site": "1",
                    "nom_zone_sensible": "Forêt",
                    "dans_zone_sensible": True,
                    "proximite_zone_sensible": True,
                },
                {
                    # ligne enregistrée avec l'ancien schéma
                    "id_site": "1",
                    "superficie": 999.0,
                    "dans_zone_sensible": True,
                    "proximite_zone_sensible": False,
                },
            ],
        },
    )
    client.force_login(alice)

    response = client.get(f"/vsme/{rapport_vsme.id}/export/xlsx")

    assert response["Content-Disposition"] == "filename=vsme.xlsx"
    assert (
        response["content-type"]
        == "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    )
    workbook = load_workbook(filename=BytesIO(response.content))
    onglet = workbook["B5"]
    assert onglet["A4"].value == "1"
    assert onglet["B4"].value == "Forêt"
    assert onglet["C4"].value == "OUI"
    assert onglet["D4"].value == "OUI"
    assert onglet["A5"].value == "1"
    assert onglet["B5"].value is None
    assert onglet["C5"].value == "OUI"
    assert onglet["D5"].value == "NON"


def test_telechargement_d_un_rapport_vsme_au_format_xlsx_B6(
    client, entreprise_factory, alice
):
    entreprise = entreprise_factory(utilisateur=alice)
    rapport_vsme = RapportVSME.objects.create(entreprise=entreprise, annee=2025)
    Indicateur.objects.create(
        rapport_vsme=rapport_vsme,
        schema_id="B6-35",
        data={"total_prelevements_eau": 2222},
    )
    Indicateur.objects.create(
        rapport_vsme=rapport_vsme,
        schema_id="B6-36",
        data={
            "non_pertinent": False,
            "consommation_eau": 1111,
            "consommation_eau_sites_sensibles": 333,
        },
    )
    client.force_login(alice)

    response = client.get(f"/vsme/{rapport_vsme.id}/export/xlsx")

    assert response["Content-Disposition"] == "filename=vsme.xlsx"
    assert (
        response["content-type"]
        == "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    )
    workbook = load_workbook(filename=BytesIO(response.content))
    onglet = workbook["B6"]
    assert onglet["A4"].value == 2222
    assert onglet["B4"].value == 1111
    assert onglet["C4"].value == 333


def test_telechargement_d_un_rapport_vsme_au_format_xlsx_B7(
    client, entreprise_factory, alice
):
    entreprise = entreprise_factory(utilisateur=alice)
    rapport_vsme = RapportVSME.objects.create(entreprise=entreprise, annee=2025)
    Indicateur.objects.create(
        rapport_vsme=rapport_vsme,
        schema_id="B7-37",
        data={"non_pertinent": False, "economie_circulaire": "PRINCIPES"},
    )
    client.force_login(alice)

    response = client.get(f"/vsme/{rapport_vsme.id}/export/xlsx")

    assert response["Content-Disposition"] == "filename=vsme.xlsx"
    assert (
        response["content-type"]
        == "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    )
    workbook = load_workbook(filename=BytesIO(response.content))
    onglet = workbook["B7"]
    assert onglet["A4"].value == "PRINCIPES"


def test_telechargement_d_un_rapport_vsme_au_format_xlsx_B8(
    client, entreprise_factory, alice
):
    entreprise = entreprise_factory(utilisateur=alice)
    rapport_vsme = RapportVSME.objects.create(entreprise=entreprise, annee=2025)
    # Indicateur pays
    Indicateur.objects.create(
        rapport_vsme=rapport_vsme,
        schema_id="B1-24-e-vi",
        data={"pays": ["FIN", "FRA"]},
    )
    # Indicateur effectifs par pays
    Indicateur.objects.create(
        rapport_vsme=rapport_vsme,
        schema_id="B8-39-c",
        data={
            "effectifs_pays": {
                "FIN": {"nombre_salaries": 30},
                "FRA": {"nombre_salaries": 12},
            }
        },
    )
    # Indicateur effectifs par type de contrat
    Indicateur.objects.create(
        rapport_vsme=rapport_vsme,
        schema_id="B8-39-a",
        data={
            "effectifs_type_de_contrat": {
                "contrat_permanent": {"nombre_salaries": 40.5},
                "contrat_temporaire": {"nombre_salaries": 1.5},
            }
        },
    )
    client.force_login(alice)

    response = client.get(f"/vsme/{rapport_vsme.id}/export/xlsx")

    assert response["Content-Disposition"] == "filename=vsme.xlsx"
    assert (
        response["content-type"]
        == "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    )
    workbook = load_workbook(filename=BytesIO(response.content))
    onglet = workbook["B8"]
    assert onglet["A4"].value == 40.5
    assert onglet["B4"].value == 1.5
    assert onglet["G4"].value == "FINLANDE"
    assert onglet["H4"].value == 30
    assert onglet["G5"].value == "FRANCE"
    assert onglet["H5"].value == 12


def test_telechargement_d_un_rapport_vsme_au_format_xlsx_B9(
    client, entreprise_factory, alice
):
    entreprise = entreprise_factory(utilisateur=alice)
    rapport_vsme = RapportVSME.objects.create(entreprise=entreprise, annee=2025)
    Indicateur.objects.create(
        rapport_vsme=rapport_vsme,
        schema_id="B9-41a",
        data={"nombre_accidents_travail": 55, "taux_accidents_travail": 12.3},
    )
    Indicateur.objects.create(
        rapport_vsme=rapport_vsme,
        schema_id="B9-41b",
        data={"deces_accidents_travail": 2, "deces_maladies_professionnelles": 1},
    )
    client.force_login(alice)

    response = client.get(f"/vsme/{rapport_vsme.id}/export/xlsx")

    assert response["Content-Disposition"] == "filename=vsme.xlsx"
    assert (
        response["content-type"]
        == "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    )
    workbook = load_workbook(filename=BytesIO(response.content))
    onglet = workbook["B9"]
    assert onglet["A4"].value == 55
    assert onglet["B4"].value == 12.3
    assert onglet["C4"].value == 2
    assert onglet["D4"].value == 1


def test_telechargement_d_un_rapport_vsme_au_format_xlsx_B10(
    client, entreprise_factory, alice
):
    entreprise = entreprise_factory(utilisateur=alice)
    rapport_vsme = RapportVSME.objects.create(entreprise=entreprise, annee=2025)
    Indicateur.objects.create(
        rapport_vsme=rapport_vsme,
        schema_id="B10-42-a",
        data={
            "respect_salaire_minimum": True,
        },
    )
    client.force_login(alice)

    response = client.get(f"/vsme/{rapport_vsme.id}/export/xlsx")

    assert response["Content-Disposition"] == "filename=vsme.xlsx"
    assert (
        response["content-type"]
        == "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    )
    workbook = load_workbook(filename=BytesIO(response.content))
    onglet = workbook["B10"]
    assert onglet["A4"].value == "OUI"


def test_telechargement_d_un_rapport_vsme_au_format_xlsx_B10_avec_champ_calculé(
    client, entreprise_factory, alice
):
    entreprise = entreprise_factory(utilisateur=alice)
    rapport_vsme = RapportVSME.objects.create(entreprise=entreprise, annee=2025)
    Indicateur.objects.create(
        rapport_vsme=rapport_vsme,
        schema_id="B10-42-b",
        data={
            "remuneration_horaire_hommes": 2,
            "remuneration_horaire_femmes": 1,
        },
    )
    client.force_login(alice)

    response = client.get(f"/vsme/{rapport_vsme.id}/export/xlsx")

    assert response["Content-Disposition"] == "filename=vsme.xlsx"
    assert (
        response["content-type"]
        == "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    )
    workbook = load_workbook(filename=BytesIO(response.content))
    onglet = workbook["B10"]
    assert onglet["D4"].value == 50  # résultat de ecart_remuneration_hommes_femmes


def test_telechargement_d_un_rapport_vsme_au_format_xlsx_B10_heures_de_formation(
    client, rapport_vsme, alice
):
    rapport_vsme.indicateurs.create(
        schema_id="B10-42-d",
        data={"nombre_moyen_heures_formation": 12.5},
    )
    client.force_login(alice)

    response = client.get(f"/vsme/{rapport_vsme.id}/export/xlsx")

    workbook = load_workbook(filename=BytesIO(response.content))
    onglet = workbook["B10"]
    assert onglet["G4"].value == 12.5


def test_telechargement_d_un_rapport_vsme_au_format_xlsx_B11(
    client, entreprise_factory, alice
):
    entreprise = entreprise_factory(utilisateur=alice)
    rapport_vsme = RapportVSME.objects.create(entreprise=entreprise, annee=2025)
    Indicateur.objects.create(
        rapport_vsme=rapport_vsme,
        schema_id="B11-43-p1",
        data={"non_pertinent": False, "nombre_condamnations": 0},
    )
    client.force_login(alice)

    response = client.get(f"/vsme/{rapport_vsme.id}/export/xlsx")

    assert response["Content-Disposition"] == "filename=vsme.xlsx"
    assert (
        response["content-type"]
        == "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    )
    workbook = load_workbook(filename=BytesIO(response.content))
    onglet = workbook["B11"]
    assert onglet["A4"].value == 0


def test_telechargement_d_un_rapport_vsme_C1_present_si_choix_module_complet(
    client, rapport_vsme, alice
):
    indicateur_choix_module = "B1-24-a"
    rapport_vsme.indicateurs.create(
        schema_id=indicateur_choix_module,
        data={"choix_module": rapport_vsme.CHOIX_MODULE_COMPLET},
    )

    texte_long = """
    Lorem ipsum dolor sit amet, consectetur adipiscing elit. Vivamus fermentum tellus vitae elit consequat, eget sollicitudin justo sodales. Maecenas semper mi id nisl posuere condimentum. Phasellus ac lectus efficitur, efficitur nibh id, convallis purus. Quisque venenatis tortor et turpis dapibus congue. Cras tempor feugiat mollis. Nam elementum rutrum erat, sed ullamcorper neque semper ut. Sed diam nisl, blandit eget mauris sed, dapibus cursus odio. Proin porttitor suscipit sapien, nec dapibus ex fermentum nec. Phasellus tellus libero, tristique vehicula ligula nec, porta egestas eros.

    Mauris euismod maximus nisl, in suscipit quam sollicitudin eget. Phasellus non facilisis sapien. Morbi sit amet pharetra lorem. Pellentesque dapibus turpis neque, eget egestas quam consequat et. Mauris finibus quis augue ut posuere. Praesent in pretium ipsum, id mollis tortor. Donec viverra nunc eu finibus aliquam. Aliquam vitae nisl nec eros ullamcorper volutpat. Maecenas sodales at lorem ut maximus. Proin rhoncus lacinia mauris, eget suscipit velit ornare nec. Donec tempus lorem leo, quis malesuada orci pharetra eu. Vivamus rutrum, ipsum eu condimentum aliquam, lectus augue elementum nisl, vel vestibulum diam nunc a metus. Maecenas nec risus efficitur, pharetra lectus consectetur, varius lectus.
    """
    rapport_vsme.indicateurs.create(
        schema_id="C1-47-a",
        data={"produits_et_services": texte_long},
    )
    client.force_login(alice)

    response = client.get(f"/vsme/{rapport_vsme.id}/export/xlsx")
    workbook = load_workbook(filename=BytesIO(response.content))
    onglet = workbook["C1"]
    assert onglet["A4"].value == texte_long


def test_telechargement_d_un_rapport_vsme_C1_absent_si_choix_module_base(
    client, rapport_vsme, alice
):
    indicateur_choix_module = "B1-24-a"
    rapport_vsme.indicateurs.create(
        schema_id=indicateur_choix_module,
        data={"choix_module": rapport_vsme.CHOIX_MODULE_BASE},
    )
    client.force_login(alice)

    response = client.get(f"/vsme/{rapport_vsme.id}/export/xlsx")
    workbook = load_workbook(filename=BytesIO(response.content))
    assert "C1" not in workbook.sheetnames


def test_telechargement_d_un_rapport_vsme_C2(client, rapport_vsme, alice):
    # active l'unique indicateur de C2 en déclarant des pratiques durables dans l'indicateur de B2
    rapport_vsme.indicateurs.create(
        rapport_vsme=rapport_vsme,
        schema_id="B2-26",
        data={
            "declaration_durabilite": {
                "changement_climatique": {
                    "pratiques": True,
                    "accessibles": True,
                    "cibles": True,
                },
                "pollution": {
                    "pratiques": True,
                    "accessibles": True,
                    "cibles": False,
                },
            }
        },
    )

    rapport_vsme.indicateurs.create(
        schema_id="C2-48",
        data={
            "description_durabilite": {
                "changement_climatique": {
                    "description_pratiques": "Lorem ipsum",
                    "description_cibles": "Lorem ipsum",
                    "niveau_hierarchique": "Cadre",
                },
                "pollution": {
                    "description_pratiques": "Lorem ipsum",
                    "description_cibles": "",
                    "niveau_hierarchique": "",
                },
            }
        },
    )
    client.force_login(alice)

    response = client.get(f"/vsme/{rapport_vsme.id}/export/xlsx")
    workbook = load_workbook(filename=BytesIO(response.content))
    onglet = workbook["C2"]
    assert onglet["B5"].value == "Lorem ipsum"
    assert onglet["C5"].value == "Lorem ipsum"
    assert onglet["D5"].value == "Cadre"

    assert onglet["B6"].value == "Lorem ipsum"
    assert not onglet["C6"].value
    assert not onglet["D6"].value


def test_telechargement_d_un_rapport_vsme_C3(client, rapport_vsme, alice):
    rapport_vsme.indicateurs.create(
        schema_id="C3-54-p1",
        data={
            "annee_reference": 2020,
            "annee_cible": 2030,
            "cibles_reduction_emissions_GES_scopes_1_2": {
                "scope_1": {
                    "valeur_reference": Decimal("100"),
                    "valeur_cible": Decimal("70"),
                    "actions_prevues": "Lorem ipsum",
                },
                "scope_2_localisation": {
                    "valeur_reference": Decimal("50"),
                    "valeur_cible": Decimal("40"),
                    "actions_prevues": "Lorem ipsum",
                },
            },
        },
    )
    client.force_login(alice)

    response = client.get(f"/vsme/{rapport_vsme.id}/export/xlsx")
    workbook = load_workbook(filename=BytesIO(response.content))
    onglet = workbook["C3"]
    assert onglet["A4"].value == 2020
    assert onglet["B4"].value == 2030
    assert onglet["D4"].value == 100
    assert onglet["E4"].value == 70
    assert onglet["F4"].value == "-30.0%"  # réduction calculée
    assert onglet["G4"].value == "Lorem ipsum"

    assert onglet["D5"].value == 50
    assert onglet["E5"].value == 40
    assert onglet["F5"].value == "-20.0%"  # réduction calculée
    assert onglet["G5"].value == "Lorem ipsum"

    assert onglet["D6"].value == 150  # total calculé
    assert onglet["E6"].value == 110  # total calculé
    assert onglet["F6"].value == "-26.7%"  # réduction totale calculée
    assert not onglet["G6"].value


def test_telechargement_d_un_rapport_vsme_C4(client, rapport_vsme, alice):
    rapport_vsme.indicateurs.create(
        schema_id="C4-57",
        data={
            "aleas_et_risques_climatiques": [
                {
                    "id_risque": 1,
                    "description": "Risque 1",
                    "methode_evaluation": "Méthode 1",
                    "horizon_temporel": "court_terme",
                    "actions_entreprises": "Lorem Ipsum",
                },
                {
                    "id_risque": 2,
                    "description": "Risque 2",
                    "methode_evaluation": "Méthode 2",
                    "horizon_temporel": "moyen_terme",
                    "actions_entreprises": "Lorem Ipsum",
                },
            ],
        },
    )
    rapport_vsme.indicateurs.create(
        schema_id="C4-58",
        data={
            "impacts_financiers_risques_climatiques": {
                "1": {
                    "impacts_financiers": True,
                    "description_impacts_financiers": "Lorem Ipsum",
                    "niveau_risque": "moyen",
                    "horizon": "moyen_terme",
                },
                "2": {
                    "impacts_financiers": False,
                    "description_impacts_financiers": "",
                    "niveau_risque": "eleve",
                    "horizon": "court_terme",
                },
            }
        },
    )
    client.force_login(alice)

    response = client.get(f"/vsme/{rapport_vsme.id}/export/xlsx")
    workbook = load_workbook(filename=BytesIO(response.content))
    onglet = workbook["C4"]
    assert onglet["A4"].value == 1
    assert onglet["B4"].value == "Risque 1"
    assert onglet["C4"].value == "Méthode 1"
    assert onglet["D4"].value == "Court terme"
    assert onglet["E4"].value == "Lorem Ipsum"
    assert onglet["F4"].value == "OUI"
    assert onglet["G4"].value == "Lorem Ipsum"
    assert onglet["H4"].value == "Moyen"
    assert onglet["I4"].value == "Moyen terme"

    assert onglet["A5"].value == 2
    assert onglet["B5"].value == "Risque 2"
    assert onglet["C5"].value == "Méthode 2"
    assert onglet["D5"].value == "Moyen terme"
    assert onglet["E5"].value == "Lorem Ipsum"
    assert onglet["F5"].value == "NON"
    assert not onglet["G5"].value
    assert onglet["H5"].value == "Élevé"
    assert onglet["I5"].value == "Court terme"


def test_telechargement_d_un_rapport_vsme_C5(client, rapport_vsme, alice):
    rapport_vsme.indicateurs.create(
        schema_id="C5-40", data={"taux_rotation_personnel": Decimal("12.5")}
    )
    rapport_vsme.indicateurs.create(
        schema_id="C5-59",
        data={
            "nombre_hommes_parmi_encadrement": Decimal("10.0"),
            "nombre_femmes_parmi_encadrement": Decimal("1.5"),
        },
    )
    client.force_login(alice)

    response = client.get(f"/vsme/{rapport_vsme.id}/export/xlsx")
    workbook = load_workbook(filename=BytesIO(response.content))
    onglet = workbook["C5"]
    assert onglet["A4"].value == 12.5
    assert onglet["B4"].value == 10
    assert onglet["C4"].value == 1.5
    assert onglet["D4"].value == 0.15  # ratio femmes/hommes calculé automatiquement


def test_telechargement_d_un_rapport_vsme_C6(client, rapport_vsme, alice):
    rapport_vsme.indicateurs.create(
        schema_id="C6-61-ab",
        data={
            "politique_travail_des_enfants": True,
            "politique_travail_force": True,
            "politique_traite_des_etres_humains": False,
            "politique_discrimination": True,
            "politique_prevention_des_accidents": True,
            "autres_politiques": "Politique santé",
        },
    )
    client.force_login(alice)

    response = client.get(f"/vsme/{rapport_vsme.id}/export/xlsx")
    workbook = load_workbook(filename=BytesIO(response.content))
    onglet = workbook["C6"]
    assert onglet["A4"].value == "OUI"
    assert onglet["B4"].value == "OUI"
    assert onglet["C4"].value == "NON"
    assert onglet["D4"].value == "OUI"
    assert onglet["E4"].value == "OUI"
    assert onglet["F4"].value == "Politique santé"


def test_telechargement_d_un_rapport_vsme_C7(client, rapport_vsme, alice):
    rapport_vsme.indicateurs.create(
        schema_id="C7-62-ab",
        data={
            "incidents_travail_des_enfants_internes": True,
            "incidents_travail_force_internes": False,
            "incidents_traite_des_etres_humains_internes": False,
            "incidents_discrimination_internes": False,
            "autres_incidents_internes": "Santé et sécurité",
            "actions_incidents_internes": "Lorem Ipsum",
        },
    )
    client.force_login(alice)

    response = client.get(f"/vsme/{rapport_vsme.id}/export/xlsx")
    workbook = load_workbook(filename=BytesIO(response.content))
    onglet = workbook["C7"]
    assert onglet["A4"].value == "OUI"
    assert onglet["B4"].value == "NON"
    assert onglet["C4"].value == "NON"
    assert onglet["D4"].value == "NON"
    assert onglet["E4"].value == "Santé et sécurité"
    assert onglet["F4"].value == "Lorem Ipsum"


def test_telechargement_d_un_rapport_vsme_C8(client, rapport_vsme, alice):
    rapport_vsme.indicateurs.create(
        schema_id="C8-63",
        data={
            "chiffre_affaires_armes_controversees": 10,
            "chiffre_affaires_tabac": 20,
            "chiffre_affaires_charbon": 30,
            "chiffre_affaires_petrole": 40,
            "chiffre_affaires_gaz": 0,
            "chiffre_affaires_pesticides": 50,
        },
    )
    client.force_login(alice)

    response = client.get(f"/vsme/{rapport_vsme.id}/export/xlsx")
    workbook = load_workbook(filename=BytesIO(response.content))
    onglet = workbook["C8"]
    assert onglet["A4"].value == 10
    assert onglet["B4"].value == 20
    assert onglet["C4"].value == 30
    assert onglet["D4"].value == 40
    assert onglet["E4"].value == 0
    assert onglet["F4"].value == 70
    assert onglet["G4"].value == 50


def test_telechargement_d_un_rapport_vsme_C9(client, rapport_vsme, alice):
    rapport_vsme.indicateurs.create(
        schema_id="C9-65",
        data={
            "ratio_mixite_organe_gouvernance": 1,
        },
    )
    client.force_login(alice)

    response = client.get(f"/vsme/{rapport_vsme.id}/export/xlsx")
    workbook = load_workbook(filename=BytesIO(response.content))
    onglet = workbook["C9"]
    assert onglet["A4"].value == 1


def test_telechargement_d_un_rapport_vsme_plusieurs_exigences_de_publications(
    client, rapport_vsme, alice
):
    rapport_vsme.indicateurs.create(
        schema_id="B1-24-a",
        data={"choix_module": rapport_vsme.CHOIX_MODULE_COMPLET},
    )
    rapport_vsme.indicateurs.create(
        schema_id="B11-43-p1",
        data={"non_pertinent": False, "nombre_condamnations": 0},
    )
    client.force_login(alice)

    response = client.get(f"/vsme/{rapport_vsme.id}/export/xlsx")
    workbook = load_workbook(filename=BytesIO(response.content))
    onglet_B1 = workbook["B1"]
    onglet_B11 = workbook["B11"]
    assert onglet_B1["A4"].value == "Module complet"
    assert onglet_B11["A4"].value == 0


def test_telechargement_d_un_rapport_vsme_inexistant(client, entreprise_factory, alice):
    entreprise = entreprise_factory(utilisateur=alice)
    client.force_login(alice)

    response = client.get("/vsme/42/export/xlsx")

    assert response.status_code == 404


def test_telechargement_d_un_rapport_vsme_redirige_vers_la_connexion_si_non_connecté(
    client, entreprise_factory, alice
):
    entreprise = entreprise_factory(utilisateur=alice)
    rapport_vsme = RapportVSME.objects.create(entreprise=entreprise, annee=2025)

    response = client.get(f"/vsme/{rapport_vsme.id}/export/xlsx")

    assert response.status_code == 302

    response = client.get(
        reverse("analyseia:synthese_resultat_v1", args=[entreprise.id_public, 42]),
    )

    assert response.status_code == 302
