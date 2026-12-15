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
