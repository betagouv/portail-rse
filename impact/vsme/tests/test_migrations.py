from importlib import import_module

from django.apps import apps

from vsme.models import Indicateur
from vsme.models import RapportVSME


def test_supprime_B2_26_non_pertinent(entreprise_factory, alice):
    migration = import_module("vsme.migrations.0004_supprime_B2_26_non_pertinent")
    entreprise = entreprise_factory(utilisateur=alice)
    rapports = [
        RapportVSME.objects.create(entreprise=entreprise, annee=annee)
        for annee in (2024, 2025, 2026)
    ]
    non_pertinent = Indicateur.objects.create(
        rapport_vsme=rapports[0], schema_id="B2-26", data={"non_pertinent": True}
    )
    autre_indicateur = Indicateur.objects.create(
        rapport_vsme=rapports[0], schema_id="B2-26-p1", data={"non_pertinent": True}
    )
    pertinent = Indicateur.objects.create(
        rapport_vsme=rapports[1], schema_id="B2-26", data={"non_pertinent": False}
    )
    sans_marqueur = Indicateur.objects.create(
        rapport_vsme=rapports[2], schema_id="B2-26", data={}
    )

    migration.supprime_B2_26_non_pertinent(apps, None)

    assert not Indicateur.objects.filter(pk=non_pertinent.pk).exists()
    assert set(Indicateur.objects.all()) == {
        autre_indicateur,
        pertinent,
        sans_marqueur,
    }


def test_convertit_B7_38_ab_en_pourcentage(entreprise_factory, alice):
    migration = import_module("vsme.migrations.0005_convertit_B7_38_ab_en_pourcentage")
    rapport = RapportVSME.objects.create(
        entreprise=entreprise_factory(utilisateur=alice), annee=2025
    )
    indicateur = Indicateur.objects.create(
        rapport_vsme=rapport,
        schema_id="B7-38-ab",
        data={
            "gestion_dechets": [
                {
                    "total_dechets": total,
                    "recyclage_ou_reutilisation": recycles,
                    "elimines": elimines,
                }
                for total, recycles, elimines in (
                    ("5", "1", "4"),
                    ("6", "4", "2"),
                    ("0", "0", "0"),
                    ("", "", ""),
                )
            ],
        },
    )

    migration.convertit_B7_38_ab_en_pourcentage(apps, None)

    indicateur.refresh_from_db()
    assert [tuple(dechet.values()) for dechet in indicateur._data["gestion_dechets"]] == [
        ("5", "20.00", "80.00"),
        ("6", "66.67", "33.33"),
        ("0", "0", "0"),
        ("", "", ""),
    ]


def test_deplace_B8_40_vers_C5_40(entreprise_factory, alice):
    migration = import_module("vsme.migrations.0006_deplace_B8_40_vers_C5_40")
    entreprise = entreprise_factory(utilisateur=alice)
    pertinent, non_pertinent, vide = [
        Indicateur.objects.create(
            rapport_vsme=RapportVSME.objects.create(entreprise=entreprise, annee=annee),
            schema_id="B8-40",
        )
        for annee in (2024, 2025, 2026)
    ]
    for indicateur, data in (
        (pertinent, {"non_pertinent": False, "taux_rotation_personnel": "12.5"}),
        (non_pertinent, {"non_pertinent": True, "taux_rotation_personnel": "98"}),
        (vide, {}),
    ):
        Indicateur.objects.filter(pk=indicateur.pk).update(_data=data)

    migration.deplace_B8_40_vers_C5_40(apps, None)

    for indicateur in (pertinent, non_pertinent, vide):
        indicateur.refresh_from_db()
    assert pertinent.schema_id == "C5-40"
    assert pertinent.data["taux_rotation_personnel"] == 12.5
    assert non_pertinent.schema_id == "B8-40"
    assert vide.schema_id == "B8-40"
