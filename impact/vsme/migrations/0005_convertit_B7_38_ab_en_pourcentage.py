from decimal import Decimal

from django.db import migrations


def pourcentage(quantite, total):
    return round(quantite / total * 100, 2)


def convertit_B7_38_ab_en_pourcentage(apps, schema_editor):
    # Les déchets recyclés et éliminés étaient en tonnes, ils sont désormais en % du total
    Indicateur = apps.get_model("vsme", "Indicateur")
    for indicateur in Indicateur.objects.filter(schema_id="B7-38-ab"):
        for dechet in (indicateur._data or {}).get("gestion_dechets") or []:
            total = Decimal(dechet.get("total_dechets") or 0)
            recycles = dechet.get("recyclage_ou_reutilisation")
            elimines = dechet.get("elimines")
            if not total or recycles in (None, "") or elimines in (None, ""):
                continue
            recycles, elimines = Decimal(recycles), Decimal(elimines)
            pourcentage_recycles = pourcentage(recycles, total)
            if recycles + elimines == total:
                # garantit un total de 100 % malgré l'arrondi
                pourcentage_elimines = 100 - pourcentage_recycles
            else:
                pourcentage_elimines = pourcentage(elimines, total)
            dechet["recyclage_ou_reutilisation"] = str(pourcentage_recycles)
            dechet["elimines"] = str(pourcentage_elimines)
        indicateur.save(update_fields=["_data"])


class Migration(migrations.Migration):

    dependencies = [
        ("vsme", "0004_supprime_B2_26_non_pertinent"),
    ]

    operations = [
        migrations.RunPython(convertit_B7_38_ab_en_pourcentage),
    ]
