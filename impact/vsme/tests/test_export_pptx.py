from pathlib import Path

import pytest
from django.conf import settings
from django.urls import reverse
from pptx import Presentation
from pptx.enum.shapes import PP_PLACEHOLDER
from pptx.dml.color import RGBColor
from pptx.enum.text import PP_ALIGN
from pptx.util import Pt

from utils.pptx import find_slide
from utils.pptx import NOMS_DIAPO
from vsme.export_pptx import export_indicateurs
from vsme.export_pptx import export_pied_de_page
from vsme.export_pptx import export_rapport_vsme
from vsme.export_pptx import export_sommaire
from vsme.export_pptx import find_shape
from vsme.export_pptx import formate_valeur
from vsme.export_pptx import selectionne_diapos_modules_complets
from vsme.export_pptx import selectionne_diapos_non_applicables
from vsme.export_pptx import selectionne_diapos_non_pertinents
from vsme.models import EXIGENCES_DE_PUBLICATION
from vsme.models import Indicateur
from vsme.models import RapportVSME


def test_telechargement_d_un_rapport_vsme_au_format_pptx_est_privé(
    client, entreprise_factory, alice, bob
):
    entreprise = entreprise_factory(utilisateur=alice)
    rapport_vsme = RapportVSME.objects.create(entreprise=entreprise, annee=2026)
    url = f"/vsme/{rapport_vsme.id}/export/pptx"

    # non connecté
    response = client.get(url)

    assert response.status_code == 302
    connexion_url = reverse("users:login")
    assert response.url == f"{connexion_url}?next={url}"

    # connecté mais non membre de l'entreprise
    client.force_login(bob)

    response = client.get(f"/vsme/{rapport_vsme.id}/export/pptx")

    assert response.status_code == 403


def test_telechargement_d_un_rapport_vsme_au_format_pptx(
    client, entreprise_factory, alice
):
    entreprise = entreprise_factory(utilisateur=alice)
    rapport_vsme = RapportVSME.objects.create(entreprise=entreprise, annee=2026)

    client.force_login(alice)

    response = client.get(f"/vsme/{rapport_vsme.id}/export/pptx")

    assert response["Content-Disposition"] == "filename=vsme.pptx"
    assert (
        response["content-type"]
        == "application/vnd.openxmlformats-officedocument.presentationml.presentation"
    )


def test_telechargement_d_un_rapport_vsme_au_format_pptx_fonctionne_avec_anciens_indicateurs_en_base(
    entreprise_factory, alice
):
    """certains indicateurs ont disparu et ne doive pas empècher l'export du pptx"""
    entreprise = entreprise_factory(utilisateur=alice)
    rapport_vsme = RapportVSME.objects.create(entreprise=entreprise, annee=2026)
    indicateur = Indicateur(
        rapport_vsme=rapport_vsme,
        schema_id="B99-99",  # ce module n'existe pas dans les schémaa JSON
        data={"ancienne_donnee": "ne sert plus"},
    )
    indicateur.save()
    chemin_pptx = Path(settings.BASE_DIR, "vsme/exports/vsme.pptx")
    presentation = Presentation(chemin_pptx)

    export_rapport_vsme(rapport_vsme, presentation)

    # réussite car ne lève pas d'exception KeyError


@pytest.mark.parametrize(
    "visibilite_selon_module", [("base", False), ("complet", True)]
)
def test_export_du_sommaire_pptx_selon_le_module_selectionné(
    visibilite_selon_module, entreprise_factory, alice
):
    choix_module, visibilite = visibilite_selon_module
    entreprise = entreprise_factory(utilisateur=alice)
    rapport_vsme = RapportVSME.objects.create(entreprise=entreprise, annee=2026)
    indicateur = Indicateur(
        rapport_vsme=rapport_vsme,
        schema_id="B1-24-a",  # choix du module
        data={"choix_module": choix_module},
    )
    indicateur.save()
    chemin_pptx = Path(settings.BASE_DIR, "vsme/exports/vsme.pptx")
    presentation = Presentation(chemin_pptx)

    export_sommaire(rapport_vsme, presentation)

    shapes = find_slide(presentation, "sommaire").shapes
    assert (
        bool(find_shape(shapes, "Round Same-side Corner of Rectangle 22")) == visibilite
    )
    assert (
        bool(find_shape(shapes, "Round Same-side Corner of Rectangle 23")) == visibilite
    )


def test_export_pptx_d_un_champ_nombre_entier(entreprise_factory, alice):
    entreprise = entreprise_factory(utilisateur=alice)
    rapport_vsme = RapportVSME.objects.create(entreprise=entreprise, annee=2026)
    indicateur = Indicateur(
        rapport_vsme=rapport_vsme,
        schema_id="B1-24-e-iii",  # bilan
        data={"bilan": 12345},
    )
    chemin_pptx = Path(settings.BASE_DIR, "vsme/exports/vsme.pptx")
    presentation = Presentation(chemin_pptx)

    export_indicateurs([indicateur], presentation)

    shapes = find_slide(presentation, "B1-infos-generales").shapes
    for shape in shapes:
        if shape.name == "B1-24-e-iii":
            assert shape.text_frame.paragraphs[1].runs[0].text == "12345 euros"


def test_export_pptx_d_un_champ_texte_long(entreprise_factory, alice):
    """il peut avoir des 'paragraphs' vides à la fin qu'il faut ignorer"""
    entreprise = entreprise_factory(utilisateur=alice)
    rapport_vsme = RapportVSME.objects.create(entreprise=entreprise, annee=2026)
    indicateur = Indicateur(
        rapport_vsme=rapport_vsme,
        schema_id="B7-37",  # Principes de l'économie circulaire
        data={"non_pertinent": False, "economie_circulaire": "PRINCIPES"},
    )
    chemin_pptx = Path(settings.BASE_DIR, "vsme/exports/vsme.pptx")
    presentation = Presentation(chemin_pptx)

    export_indicateurs([indicateur], presentation)

    shapes = find_slide(presentation, "B7-economie-circulaire").shapes
    for shape in shapes:
        if shape.name == "Rounded Rectangle 8":
            assert shape.text_frame.paragraphs[1].runs[0].text == "PRINCIPES"


def test_export_pptx_d_un_champ_choix_unique(entreprise_factory, alice):
    entreprise = entreprise_factory(utilisateur=alice)
    rapport_vsme = RapportVSME.objects.create(entreprise=entreprise, annee=2026)
    indicateur = Indicateur(
        rapport_vsme=rapport_vsme,
        schema_id="B1-24-a",  # Base d’établissement
        data={"choix_module": "complet"},
    )
    chemin_pptx = Path(settings.BASE_DIR, "vsme/exports/vsme.pptx")
    presentation = Presentation(chemin_pptx)

    export_indicateurs([indicateur], presentation)

    shapes = find_slide(presentation, "B1-infos-generales").shapes
    for shape in shapes:
        if shape.name == "B1-24-a":
            assert shape.text_frame.paragraphs[1].runs[0].text == "Module complet"


def test_export_pptx_d_un_champ_choix_binaire(entreprise_factory, alice):
    entreprise = entreprise_factory(utilisateur=alice)
    rapport_vsme = RapportVSME.objects.create(entreprise=entreprise, annee=2026)
    indicateur = Indicateur(
        rapport_vsme=rapport_vsme,
        schema_id="B1-24-e-i",  # Forme juridique de l’entreprise
        data={"forme_juridique": "57", "coopérative": True},
    )
    chemin_pptx = Path(settings.BASE_DIR, "vsme/exports/vsme.pptx")
    presentation = Presentation(chemin_pptx)

    export_indicateurs([indicateur], presentation)

    shapes = find_slide(presentation, "B1-infos-generales").shapes
    for shape in shapes:
        if shape.name == "B1-24-e-i_coopérative":
            assert shape.text_frame.paragraphs[1].runs[0].text == "OUI"


def test_export_pptx_d_un_champ_choix_binaire__forme_juridique(
    entreprise_factory, alice
):
    entreprise = entreprise_factory(utilisateur=alice)
    rapport_vsme = RapportVSME.objects.create(entreprise=entreprise, annee=2026)
    indicateur = Indicateur(
        rapport_vsme=rapport_vsme,
        schema_id="B1-24-e-i",  # Forme juridique de l’entreprise
        data={"forme_juridique": "57", "coopérative": True},
    )
    chemin_pptx = Path(settings.BASE_DIR, "vsme/exports/vsme.pptx")
    presentation = Presentation(chemin_pptx)

    export_indicateurs([indicateur], presentation)

    shapes = find_slide(presentation, "B1-infos-generales").shapes
    for shape in shapes:
        if shape.name == "B1-24-e-i_forme_juridique":
            assert (
                shape.text_frame.paragraphs[1].runs[0].text
                == "Société par actions simplifiée (SAS)"
            )


def test_export_pptx_d_un_champ_choix_multiple(entreprise_factory, alice):
    entreprise = entreprise_factory(utilisateur=alice)
    rapport_vsme = RapportVSME.objects.create(entreprise=entreprise, annee=2026)
    indicateur = Indicateur(
        rapport_vsme=rapport_vsme,
        schema_id="B1-24-e-ii",  # Code(s) NACE
        data={"nace": ["03.11", "03.21", "03.30"]},
    )
    chemin_pptx = Path(settings.BASE_DIR, "vsme/exports/vsme.pptx")
    presentation = Presentation(chemin_pptx)

    export_indicateurs([indicateur], presentation)

    shapes = find_slide(presentation, "B1-infos-generales").shapes
    for shape in shapes:
        if shape.name == "B1-24-e-ii":
            assert (
                shape.text_frame.paragraphs[1].runs[0].text
                == "Pêche en mer, Aquaculture en mer, Activités de soutien à la pêche et l’aquaculture"
            )


def test_export_pptx_d_un_champ_tableau(entreprise_factory, alice):
    entreprise = entreprise_factory(utilisateur=alice)
    rapport_vsme = RapportVSME.objects.create(entreprise=entreprise, annee=2026)
    indicateur = Indicateur(
        rapport_vsme=rapport_vsme,
        schema_id="B1-24-e-vii",  # Liste des sites
        data={
            "sites": [
                {
                    "id_site": 1,
                    "nom_site": "usine",
                    "adresse": "rue du secondaire",
                    "code_postal": "1028",
                    "ville": "Tirana",
                    "pays": "ALB",
                    "geolocalisation": "[1,2]",
                },
                {
                    "id_site": 2,
                    "nom_site": "bureaux",
                    "adresse": "rue du tertiaire",
                    "code_postal": "33000",
                    "ville": "Bordeaux",
                    "pays": "FRA",
                    "geolocalisation": "[3,4]",
                },
                {},  # il existe des cas en BdD avec un champ vide à la fin
            ]
        },
    )
    chemin_pptx = Path(settings.BASE_DIR, "vsme/exports/vsme.pptx")
    presentation = Presentation(chemin_pptx)

    export_indicateurs([indicateur], presentation)

    shapes = find_slide(presentation, "B1-sites").shapes
    for shape in shapes:
        if shape.name == "B1-25":
            tableau = shape.table
            assert tableau.cell(1, 0).text == "1"
            assert tableau.cell(1, 1).text == "usine"
            assert tableau.cell(1, 2).text == "rue du secondaire"
            assert tableau.cell(1, 3).text == "1028"
            assert tableau.cell(1, 4).text == "Tirana"
            assert tableau.cell(1, 5).text == "ALBANIE"
            assert tableau.cell(1, 6).text == "[1,2]"
            assert tableau.cell(2, 0).text == "2"
            assert tableau.cell(2, 1).text == "bureaux"
            assert tableau.cell(2, 2).text == "rue du tertiaire"
            assert tableau.cell(2, 3).text == "33000"
            assert tableau.cell(2, 4).text == "Bordeaux"
            assert tableau.cell(2, 5).text == "FRANCE"
            assert tableau.cell(2, 6).text == "[3,4]"
            paragraph = tableau.cell(2, 6).text_frame.paragraphs[0]
            assert paragraph.font.size == Pt(10)


def _exporte_indicateur(rapport_vsme, schema_id, data):
    indicateur = Indicateur(rapport_vsme=rapport_vsme, schema_id=schema_id, data=data)
    presentation = Presentation(Path(settings.BASE_DIR, "vsme/exports/vsme.pptx"))
    export_indicateurs([indicateur], presentation)
    return presentation


def _lignes_tableau(presentation, diapo, shape):
    table = find_shape(find_slide(presentation, diapo).shapes, shape).table
    return [[cell.text for cell in row.cells] for row in table.rows]


def test_export_pptx_pied_de_page(rapport_vsme):
    presentation = Presentation(Path(settings.BASE_DIR, "vsme/exports/vsme.pptx"))

    export_pied_de_page(rapport_vsme, presentation)

    pied_de_page = [
        shape.text_frame.text
        for diapo in presentation.slides
        for shape in diapo.placeholders
        if shape.placeholder_format.type == PP_PLACEHOLDER.FOOTER
    ]
    assert len(pied_de_page) == 70
    assert set(pied_de_page) == {
        f"{rapport_vsme.entreprise.denomination} - Rapport VS {rapport_vsme.annee}"
    }


def test_emplacements_des_schemas_presents_dans_le_gabarit_pptx():
    presentation = Presentation(Path(settings.BASE_DIR, "vsme/exports/vsme.pptx"))
    assert len(presentation.slides) == len(NOMS_DIAPO)

    for exigence in EXIGENCES_DE_PUBLICATION.values():
        for schema_id, schema in exigence.load_json_schema().items():
            for champ in schema["champs"]:
                export_pptx = champ.get("export_pptx", {})
                for type_diapo in ("diapo_non_pertinent", "diapo_non_applicable"):
                    if type_diapo in export_pptx:
                        assert export_pptx[type_diapo] in NOMS_DIAPO
                emplacements = export_pptx.get("multidiapos", [])
                if "diapo" in export_pptx:
                    emplacements = [export_pptx]
                for emplacement in emplacements:
                    shapes = find_slide(presentation, emplacement["diapo"]).shapes
                    noms = [shape.name for shape in shapes]
                    assert noms.count(emplacement["shape"]) == 1, (schema_id, champ)


def test_export_pptx_omission_informations(rapport_vsme):
    presentation = _exporte_indicateur(
        rapport_vsme,
        "B1-24-b",
        {
            "omission_informations": ["B6", "B9"],
            "utilisation_omission_informations": ["B9"],
        },
    )

    assert _lignes_tableau(presentation, "B1-omission-informations", "B1-25")[1:] == [
        ["B6 - Eau", "-"],
        ["B9 - Personnel: santé et sécurité", "B9 - Personnel: santé et sécurité"],
    ]


def test_export_pptx_aucune_omission_informations(rapport_vsme):
    presentation = _exporte_indicateur(
        rapport_vsme,
        "B1-24-b",
        {
            "non_pertinent": True,
            "omission_informations": [],
            "utilisation_omission_informations": [],
        },
    )

    lignes = _lignes_tableau(presentation, "B1-omission-informations", "B1-25")
    assert lignes[1][0] == "Aucune information n'a été omise"


def test_export_pptx_consommation_par_combustible(rapport_vsme):
    presentation = _exporte_indicateur(
        rapport_vsme,
        "B3-29-p2",
        {
            "consommation_energie_par_combustible": [
                {"type_combustible": "Aviation gasoline", "quantite": 1000}
            ],
            "consommation_energie_autres_combustibles": [
                {
                    "type_combustible": "Noyaux",
                    "etat_renouvelabilite": "renouvelable",
                    "energie": 12,
                }
            ],
        },
    )

    lignes = _lignes_tableau(presentation, "B3-consommation", "Table 14")
    assert len(lignes) == 3
    assert lignes[1][0] == "Aviation gasoline"
    assert lignes[1][5] == "1000 L"
    assert lignes[2] == ["Noyaux", "-", "Renouvelable", "-", "-", "-", "12"]


@pytest.mark.parametrize(
    "dans_zone, a_proximite, specificite",
    [
        (True, True, "À l'intérieur et à proximité"),
        (True, False, "À l'intérieur"),
        (False, True, "À proximité"),
        (False, False, "-"),
    ],
)
def test_export_pptx_sites_zones_sensibles(
    dans_zone, a_proximite, specificite, rapport_vsme
):
    rapport_vsme.indicateurs.create(
        schema_id="B1-24-e-vii",
        data={"sites": [{"id_site": 1, "nom_site": "Usine", "pays": "ALB"}]},
    )

    presentation = _exporte_indicateur(
        rapport_vsme,
        "B5-33",
        {
            "non_pertinent": False,
            "sites_zones_sensibles": [
                {
                    "id_site": 1,
                    "nom_zone_sensible": "Forêt",
                    "dans_zone_sensible": dans_zone,
                    "proximite_zone_sensible": a_proximite,
                },
                {
                    # ligne enregistrée avec l'ancien schéma et dont le site n'existe plus
                    "id_site": 2,
                    "superficie": "2",
                    "dans_zone_sensible": dans_zone,
                    "proximite_zone_sensible": a_proximite,
                },
            ],
        },
    )

    assert _lignes_tableau(presentation, "B5-surface", "Table 4")[2:] == [
        ["ALBANIE", "Usine", "Forêt", specificite],
        ["-", "-", "-", specificite],
    ]


def test_export_pptx_non_pertinent_alors_que_le_schema_ne_le_permet_plus(rapport_vsme):
    presentation = _exporte_indicateur(
        rapport_vsme, "C1-47-d", {"non_pertinent": True, "strategie_durabilite": ""}
    )

    export_pptx = Indicateur.get_schema("C1-47-d")["champs"][0]["export_pptx"]
    shapes = find_slide(presentation, export_pptx["diapo"]).shapes
    assert "Non pertinent" in find_shape(shapes, export_pptx["shape"]).text_frame.text


def test_export_pptx_dans_une_cellule_de_tableau(rapport_vsme):
    presentation = _exporte_indicateur(
        rapport_vsme,
        "B9-41b",
        {"deces_accidents_travail": 2, "deces_maladies_professionnelles": 1},
    )

    assert _lignes_tableau(presentation, "B9-accidents", "B9-41b")[1] == ["2", "1"]


def test_export_pptx_champ_absent_des_donnees_enregistrees(rapport_vsme):
    """un champ ajouté depuis l'enregistrement ne doit pas être exporté avec la valeur 0"""
    presentation = _exporte_indicateur(
        rapport_vsme, "B9-41b", {"deces_accidents_travail": 2}
    )

    assert _lignes_tableau(presentation, "B9-accidents", "B9-41b")[1] == ["2", "-"]


def test_export_pptx_d_un_champ_tableau_à_lignes_fixes_avec_choix_binaire_radio(
    entreprise_factory, alice
):
    entreprise = entreprise_factory(utilisateur=alice)
    rapport_vsme = RapportVSME.objects.create(entreprise=entreprise, annee=2026)
    indicateur = Indicateur(
        rapport_vsme=rapport_vsme,
        schema_id="B2-26",  # Déclaration des pratiques et politiques de durabilité
        data={
            "non_pertinent": False,
            "declaration_durabilite": {
                "changement_climatique": {
                    "pratiques": False,
                    "accessibles": False,
                    "cibles": True,
                },
                "pollution": {"pratiques": True, "accessibles": True, "cibles": False},
                "eau": {"pratiques": False, "accessibles": False, "cibles": True},
                "biodiversite": {
                    "pratiques": True,
                    "accessibles": True,
                    "cibles": False,
                },
                "economie_circulaire": {
                    "pratiques": False,
                    "accessibles": False,
                    "cibles": True,
                },
                "personnel": {"pratiques": True, "accessibles": True, "cibles": False},
                "travailleurs": {
                    "pratiques": False,
                    "accessibles": False,
                    "cibles": True,
                },
                "communautes": {
                    "pratiques": True,
                    "accessibles": True,
                    "cibles": False,
                },
                "consommateurs": {
                    "pratiques": False,
                    "accessibles": False,
                    "cibles": True,
                },
                "conduite_affaires": {
                    "pratiques": True,
                    "accessibles": True,
                    "cibles": False,
                },
            },
        },
    )
    chemin_pptx = Path(settings.BASE_DIR, "vsme/exports/vsme.pptx")
    presentation = Presentation(chemin_pptx)

    export_indicateurs([indicateur], presentation)

    shapes = find_slide(presentation, "B2-pratiques").shapes
    for shape in shapes:
        if shape.name == "Table 5":
            tableau = shape.table
            assert tableau.cell(1, 0).text == "Changement climatique"
            assert tableau.cell(1, 1).text == "NON"
            assert tableau.cell(1, 2).text == "NON"
            assert tableau.cell(1, 3).text == "OUI"
            assert tableau.cell(2, 0).text == "Pollution"
            assert tableau.cell(2, 1).text == "OUI"
            assert tableau.cell(2, 2).text == "OUI"
            assert tableau.cell(2, 3).text == "NON"
            para_oui = tableau.cell(1, 3).text_frame.paragraphs[0]
            para_non = tableau.cell(1, 1).text_frame.paragraphs[0]
            assert para_oui.font.color.rgb == RGBColor(0x14, 0x5C, 0x30)
            assert para_non.font.color.rgb == RGBColor(0xC0, 0x00, 0x00)
            assert para_oui.alignment == para_non.alignment == PP_ALIGN.CENTER
            assert para_oui.font.size == para_non.font.size == Pt(10)


def test_export_pptx_d_un_champ_tableau_à_lignes_fixes_avec_données_vides(
    entreprise_factory, alice
):
    entreprise = entreprise_factory(utilisateur=alice)
    rapport_vsme = RapportVSME.objects.create(entreprise=entreprise, annee=2026)
    indicateur = Indicateur(
        rapport_vsme=rapport_vsme,
        schema_id="B3-30-p2",  # Déclaration des pratiques et politiques de durabilité
        data={
            "non_pertinent": False,
            "estimation_emissions_GES_scope_3": {
                "biens_et_services_achetes": {"emissions_brutes_GES": "23"},
                "biens_investissement": {"emissions_brutes_GES": "44"},
                "activites_secteurs_combustibles": {"emissions_brutes_GES": None},
                "transport_distribution_amont": {"emissions_brutes_GES": None},
                "dechets_produits": {"emissions_brutes_GES": None},
                "voyages_affaires": {"emissions_brutes_GES": None},
                "deplacements_domicile_travail": {"emissions_brutes_GES": None},
                "actifs_loues_amont": {"emissions_brutes_GES": None},
                "acheminement_aval": {"emissions_brutes_GES": None},
                "transformation_produits_vendus": {"emissions_brutes_GES": None},
                "utilisation_produits_vendus": {"emissions_brutes_GES": None},
                "traitement_fin_de_vie_produits_vendus": {"emissions_brutes_GES": None},
                "actifs_loues_aval": {"emissions_brutes_GES": None},
                "franchises": {"emissions_brutes_GES": None},
                "investissements": {"emissions_brutes_GES": None},
            },
            "total_estimation_emissions_GES_scope_3": {
                "total_scope_3": {"total_emissions_brutes_GES": None},
                "total_scopes_1_2_3": {"total_emissions_brutes_GES": None},
            },
        },
    )
    chemin_pptx = Path(settings.BASE_DIR, "vsme/exports/vsme.pptx")
    presentation = Presentation(chemin_pptx)

    export_indicateurs([indicateur], presentation)

    shapes = find_slide(presentation, "B3-scope3").shapes
    for shape in shapes:
        if shape.name == "Table 18":
            tableau = shape.table
            assert tableau.cell(1, 0).text == "1. Biens et services achetés"
            assert tableau.cell(1, 1).text == "23"
            assert (
                tableau.cell(3, 0).text
                == "3. Activités relevant des secteurs des combustibles et de l'énergie"
            )
            assert tableau.cell(3, 1).text == "0"


def test_export_pptx_d_un_champ_tableau_à_lignes_fixes_sans_titre_colonne(
    entreprise_factory, alice
):
    """le tableau du cumul des cibles (C3-54-p1) n'a pas de ligne de titre,
    la donnée doit donc remplir directement la première ligne du tableau"""
    entreprise = entreprise_factory(utilisateur=alice)
    rapport_vsme = RapportVSME.objects.create(entreprise=entreprise, annee=2026)
    indicateur = Indicateur(
        rapport_vsme=rapport_vsme,
        schema_id="C3-54-p1",
        data={
            "cibles_reduction_emissions_GES_scopes_1_2": {
                "scope_1": {"valeur_reference": 600, "valeur_cible": 200},
                "scope_2_localisation": {"valeur_reference": 400, "valeur_cible": 200},
            }
        },
    )
    chemin_pptx = Path(settings.BASE_DIR, "vsme/exports/vsme.pptx")
    presentation = Presentation(chemin_pptx)

    export_indicateurs([indicateur], presentation)

    shapes = find_slide(presentation, "C3-reduction-scope1et2").shapes
    for shape in shapes:
        if shape.name == "Table 3":
            tableau = shape.table
            assert tableau.cell(0, 1).text == "1000"
            assert tableau.cell(0, 2).text == "400"
            assert tableau.cell(0, 3).text == "-60.0%"


def test_export_pptx_d_un_champ_tableau_à_lignes_fixes_sur_plusieurs_diapos(
    entreprise_factory, alice
):
    entreprise = entreprise_factory(utilisateur=alice)
    rapport_vsme = RapportVSME.objects.create(entreprise=entreprise, annee=2026)
    indicateur = Indicateur(
        rapport_vsme=rapport_vsme,
        schema_id="C2-48",
        data={
            "description_durabilite": {
                "changement_climatique": {
                    "description_pratiques": "a",
                    "description_cibles": "b",
                    "niveau_hierarchique": "c",
                },
                "pollution": {
                    "description_pratiques": "d",
                    "description_cibles": "e",
                    "niveau_hierarchique": "f",
                },
                "eau": {
                    "description_pratiques": "g",
                    "description_cibles": "h",
                    "niveau_hierarchique": "i",
                },
                "biodiversite": {
                    "description_pratiques": "j",
                    "description_cibles": "k",
                    "niveau_hierarchique": "l",
                },
                "economie_circulaire": {
                    "description_pratiques": "m",
                    "description_cibles": "n",
                    "niveau_hierarchique": "o",
                },
                "personnel": {
                    "description_pratiques": "p",
                    "description_cibles": "q",
                    "niveau_hierarchique": "r",
                },
                "travailleurs": {
                    "description_pratiques": "s",
                    "description_cibles": "t",
                    "niveau_hierarchique": "u",
                },
                "communautes": {
                    "description_pratiques": "v",
                    "description_cibles": "w",
                    "niveau_hierarchique": "x",
                },
                "consommateurs": {
                    "description_pratiques": "y",
                    "description_cibles": "z",
                    "niveau_hierarchique": "aa",
                },
                "conduite_affaires": {
                    "description_pratiques": "bb",
                    "description_cibles": "cc",
                    "niveau_hierarchique": "dd",
                },
            }
        },
    )
    chemin_pptx = Path(settings.BASE_DIR, "vsme/exports/vsme.pptx")
    presentation = Presentation(chemin_pptx)

    export_indicateurs([indicateur], presentation)

    shapes = find_slide(presentation, "C2-pratiques-1").shapes
    for shape in shapes:
        if shape.name == "Table 8":
            tableau = shape.table
            assert tableau.cell(1, 0).text == "Changement climatique"
            assert tableau.cell(1, 1).text == "a"
            assert tableau.cell(2, 0).text == "Pollution"
            assert tableau.cell(2, 1).text == "d"
    shapes = find_slide(presentation, "C2-pratiques-2").shapes
    for shape in shapes:
        if shape.name == "Table 8":
            tableau = shape.table
            assert tableau.cell(1, 0).text == "Eau et ressources aquatiques et marines"
            assert tableau.cell(1, 1).text == "g"
            assert tableau.cell(2, 0).text == "Biodiversité et écosystèmes"
            assert tableau.cell(2, 1).text == "j"
    shapes = find_slide(presentation, "C2-pratiques-5").shapes
    for shape in shapes:
        if shape.name == "Table 8":
            tableau = shape.table
            assert tableau.cell(1, 0).text == "Consommateurs et utilisateurs finaux"
            assert tableau.cell(1, 1).text == "y"
            assert (
                tableau.cell(2, 0).text
                == "Conduite des affaires et lutte contre la corruption"
            )
            assert tableau.cell(2, 1).text == "bb"


def test_selectionne_diapos_non_applicables_d_un_indicateur_non_applicable(
    entreprise_factory, alice
):
    entreprise = entreprise_factory(utilisateur=alice)
    rapport_vsme = RapportVSME.objects.create(entreprise=entreprise, annee=2026)
    Indicateur.objects.create(
        rapport_vsme=rapport_vsme,
        schema_id="B1-24-e-i",  # Forme juridique de l’entreprise
        data={"forme_juridique": "57", "coopérative": False},
    )

    diapos_a_supprimer = selectionne_diapos_non_applicables(rapport_vsme)

    # "B2-26-p1" "Participation effective à la gouvernance" est non applicable
    # donc suppression de ‘diapo’
    schema_indicateur = Indicateur.get_schema("B2-26-p1")
    index_diapo_a_supprimer = schema_indicateur["champs"][0]["export_pptx"][
        "diapo"
    ]  # 10
    assert index_diapo_a_supprimer in diapos_a_supprimer


def test_selectionne_diapos_non_applicables_d_un_indicateur_applicable(
    entreprise_factory, alice
):
    # il faut supprimer la diapo non applicable
    entreprise = entreprise_factory(utilisateur=alice)
    rapport_vsme = RapportVSME.objects.create(entreprise=entreprise, annee=2026)
    Indicateur.objects.create(
        rapport_vsme=rapport_vsme,
        schema_id="B1-24-e-i",  # Forme juridique de l’entreprise
        data={"forme_juridique": "57", "coopérative": True},
    )

    diapos_a_supprimer = selectionne_diapos_non_applicables(rapport_vsme)

    # "B2-26-p1" "Participation effective à la gouvernance" est applicable
    # donc suppression de 'diapo_non_applicable'
    schema_indicateur = Indicateur.get_schema("B2-26-p1")
    index_diapo_a_supprimer = schema_indicateur["champs"][0]["export_pptx"][
        "diapo_non_applicable"
    ]  # 9
    assert index_diapo_a_supprimer in diapos_a_supprimer


def test_selectionne_diapos_non_applicables_C5_applicable(entreprise_factory, alice):
    # Module complet et au moins 50 salariés → C5 applicable.
    # Seule la diapo non applicable (68) est supprimée, la diapo (67) est gardée.
    entreprise = entreprise_factory(utilisateur=alice)
    rapport_vsme = RapportVSME.objects.create(entreprise=entreprise, annee=2026)
    Indicateur.objects.create(
        rapport_vsme=rapport_vsme,
        schema_id="B1-24-a",
        data={"choix_module": "complet"},
    )
    Indicateur.objects.create(
        rapport_vsme=rapport_vsme,
        schema_id="B1-24-e-v",
        data={"nombre_salaries": 100},
    )

    diapos_a_supprimer = selectionne_diapos_non_applicables(rapport_vsme)

    assert "C5-effectifs" not in diapos_a_supprimer
    assert "C5-effectifs-non-applicable" in diapos_a_supprimer


def test_selectionne_diapos_non_applicables_C5_non_applicable(
    entreprise_factory, alice
):
    # Moins de 50 salariés → C5 non applicable sauf le taux de rotation du personnel.
    # La diapo est gardée pour le taux de rotation, la diapo non applicable aussi.
    entreprise = entreprise_factory(utilisateur=alice)
    rapport_vsme = RapportVSME.objects.create(entreprise=entreprise, annee=2026)
    Indicateur.objects.create(
        rapport_vsme=rapport_vsme,
        schema_id="B1-24-a",
        data={"choix_module": "complet"},
    )
    Indicateur.objects.create(
        rapport_vsme=rapport_vsme,
        schema_id="B1-24-e-v",
        data={"nombre_salaries": 10},
    )

    diapos_a_supprimer = selectionne_diapos_non_applicables(rapport_vsme)

    assert "C5-effectifs" not in diapos_a_supprimer
    assert "C5-effectifs-non-applicable" not in diapos_a_supprimer


@pytest.mark.parametrize(
    "valeur, champ, attendu",
    [
        (42, {"type": "nombre_entier"}, "42"),
        (None, {"type": "nombre_entier"}, "0"),
        (0, {"type": "nombre_entier"}, "0"),
        (42, {"type": "nombre_entier", "unité": "kg"}, "42 kg"),
        (None, {"type": "nombre_entier", "unité": "kg"}, "0 kg"),
        (0, {"type": "nombre_entier", "unité": "kg"}, "0 kg"),
        (3.14, {"type": "nombre_decimal"}, "3.14"),
        (None, {"type": "nombre_decimal"}, "0"),
        (3.14, {"type": "nombre_decimal", "unité": "tonnes"}, "3.14 tonnes"),
        (None, {"type": "nombre_decimal", "unité": "tonnes"}, "0 tonnes"),
        (1, {"type": "auto_id"}, "1"),
        (
            "n/a",
            {"type": "nombre_decimal", "unité": "%", "calculé": True},
            "n/a",
        ),
        (None, {"type": "auto_id"}, "0"),
        (True, {"type": "choix_binaire"}, "OUI"),
        (False, {"type": "choix_binaire"}, "NON"),
    ],
)
def test_formate_valeur(valeur, champ, attendu):
    assert formate_valeur(valeur, champ) == attendu


def test_export_pptx_d_un_indicateur_non_pertinent(entreprise_factory, alice):
    entreprise = entreprise_factory(utilisateur=alice)
    rapport_vsme = RapportVSME.objects.create(entreprise=entreprise, annee=2026)
    indicateur = Indicateur(
        rapport_vsme=rapport_vsme,
        schema_id="B7-37",
        data={"non_pertinent": True, "economie_circulaire": "PRINCIPES"},
    )
    chemin_pptx = Path(settings.BASE_DIR, "vsme/exports/vsme.pptx")
    presentation = Presentation(chemin_pptx)

    export_indicateurs([indicateur], presentation)

    shapes = find_slide(presentation, "B7-economie-circulaire").shapes
    for shape in shapes:
        if shape.name == "Rounded Rectangle 8":
            assert shape.text_frame.paragraphs[1].runs[0].text != "PRINCIPES"


def test_export_pptx_d_un_indicateur_non_pertinent_inscrit_le_texte_non_pertinent(
    entreprise_factory, alice
):
    entreprise = entreprise_factory(utilisateur=alice)
    rapport_vsme = RapportVSME.objects.create(entreprise=entreprise, annee=2026)
    indicateur = Indicateur(
        rapport_vsme=rapport_vsme,
        schema_id="B2-26-p1",
        data={
            "non_pertinent": True,
            "participation_gouvernance": "texte de participation",
        },
    )
    chemin_pptx = Path(settings.BASE_DIR, "vsme/exports/vsme.pptx")
    presentation = Presentation(chemin_pptx)

    export_indicateurs([indicateur], presentation)

    shapes = find_slide(presentation, "B2-participation").shapes
    for shape in shapes:
        if shape.name == "Rounded Rectangle 1":
            paragraphe = None
            for p in shape.text_frame.paragraphs:
                if p.runs:
                    paragraphe = p
            assert paragraphe.runs[0].text == "Non pertinent"


def test_export_pptx_d_un_indicateur_non_pertinent_inscrit_le_texte_si_pertinent(
    entreprise_factory, alice
):
    entreprise = entreprise_factory(utilisateur=alice)
    rapport_vsme = RapportVSME.objects.create(entreprise=entreprise, annee=2026)
    indicateur = Indicateur(
        rapport_vsme=rapport_vsme,
        schema_id="B6-36",
        data={"non_pertinent": True, "consommation_eau": "500"},
    )
    chemin_pptx = Path(settings.BASE_DIR, "vsme/exports/vsme.pptx")
    presentation = Presentation(chemin_pptx)

    export_indicateurs([indicateur], presentation)

    shapes = find_slide(presentation, "B6-prelevements").shapes
    for shape in shapes:
        if shape.name == "Rounded Rectangle 15":
            paragraphe = None
            for p in shape.text_frame.paragraphs:
                if p.runs:
                    paragraphe = p
            assert paragraphe.runs[0].text == (
                "Les processus de production de l'entreprise n'entraînent pas une consommation d'eau importante"
            )


@pytest.mark.parametrize(
    "choix_module, diapos_modules_complets_vides",
    [("complet", True), ("base", False)],
)
def test_selectionne_diapos_modules_complets(
    choix_module, diapos_modules_complets_vides, entreprise_factory, alice
):
    entreprise = entreprise_factory(utilisateur=alice)
    rapport_vsme = RapportVSME.objects.create(entreprise=entreprise, annee=2026)
    Indicateur.objects.create(
        rapport_vsme=rapport_vsme,
        schema_id="B1-24-a",
        data={"choix_module": choix_module},
    )

    diapos = selectionne_diapos_modules_complets(rapport_vsme)

    if diapos_modules_complets_vides:
        assert diapos == set()
    else:
        # diapos C1 (diapo simple), C2 (multidiapos) et C5 non applicable
        assert {
            "C1-produits",
            "C1-relations-affaires",
            "C2-pratiques-1",
            "C2-pratiques-2",
            "C2-pratiques-3",
            "C2-pratiques-4",
            "C2-pratiques-5",
            "C5-effectifs-non-applicable",
        }.issubset(diapos)


@pytest.mark.parametrize(
    "non_pertinent, diapo_a_supprimer",
    [(True, {"B1-certifications"}), (False, {"B1-certifications-non-pertinent"})],
)
def test_selectionne_diapos_non_pertinents(
    non_pertinent, diapo_a_supprimer, entreprise_factory, alice
):
    entreprise = entreprise_factory(utilisateur=alice)
    rapport_vsme = RapportVSME.objects.create(entreprise=entreprise, annee=2026)
    indicateur = Indicateur(
        rapport_vsme=rapport_vsme,
        schema_id="B1-25",
        data={"non_pertinent": non_pertinent},
    )

    assert selectionne_diapos_non_pertinents([indicateur]) == diapo_a_supprimer


def test_selectionne_multidiapos_non_pertinents(entreprise_factory, alice):
    # C3-54-p2 est un indicateur multidiapos
    entreprise = entreprise_factory(utilisateur=alice)
    rapport_vsme = RapportVSME.objects.create(entreprise=entreprise, annee=2026)
    indicateur = Indicateur.objects.create(
        rapport_vsme=rapport_vsme,
        schema_id="C3-54-p2",
        data={"non_pertinent": True},
    )

    diapos_a_supprimer = selectionne_diapos_non_pertinents([indicateur])

    assert "C3-reduction-scope3-1" in diapos_a_supprimer
    assert "C3-reduction-scope3-2" in diapos_a_supprimer


def test_selectionne_diapos_non_applicables_C4_57_et_C4_58_non_applicables(
    entreprise_factory, alice
):
    # Module de base → C4-57 et C4-58 non applicables.
    # C4-57 : diapo_non_pertinent (55) == diapo_non_applicable (55) → seule diapo (54) supprimée.
    # C4-58 : diapo_non_pertinent (58) != diapo_non_applicable (57) → diapo (56) et diapo_non_pertinent (58) supprimées.
    entreprise = entreprise_factory(utilisateur=alice)
    rapport_vsme = RapportVSME.objects.create(entreprise=entreprise, annee=2026)
    Indicateur.objects.create(
        rapport_vsme=rapport_vsme,
        schema_id="B1-24-a",
        data={"choix_module": "base"},
    )

    diapos_a_supprimer = selectionne_diapos_non_applicables(rapport_vsme)

    assert "C4-aleas" in diapos_a_supprimer
    assert "C4-aleas-non-pertinent" not in diapos_a_supprimer
    assert "C4-impacts-financiers" in diapos_a_supprimer
    assert "C4-impacts-financiers-non-applicable" not in diapos_a_supprimer
    assert "C4-impacts-financiers-non-pertinents" in diapos_a_supprimer


def test_selectionne_diapos_non_applicables_C4_57_et_C4_58_applicables(
    entreprise_factory, alice
):
    # Module complet → C4-57 et C4-58 applicables.
    # C4-58 nécessite des risques climatiques dans C4-57 pour être applicable.
    # Seule diapo_non_applicable est supprimée (55 et 57).
    entreprise = entreprise_factory(utilisateur=alice)
    rapport_vsme = RapportVSME.objects.create(entreprise=entreprise, annee=2026)
    Indicateur.objects.create(
        rapport_vsme=rapport_vsme,
        schema_id="B1-24-a",
        data={"choix_module": "complet"},
    )
    Indicateur.objects.create(
        rapport_vsme=rapport_vsme,
        schema_id="C4-57",
        data={
            "aleas_et_risques_climatiques": [
                {"id_risque": 1, "description": "inondation"}
            ]
        },
    )

    diapos_a_supprimer = selectionne_diapos_non_applicables(rapport_vsme)

    assert "C4-aleas" not in diapos_a_supprimer
    assert "C4-aleas-non-pertinent" in diapos_a_supprimer
    assert "C4-impacts-financiers" not in diapos_a_supprimer
    assert "C4-impacts-financiers-non-applicable" in diapos_a_supprimer
    assert "C4-impacts-financiers-non-pertinents" not in diapos_a_supprimer
