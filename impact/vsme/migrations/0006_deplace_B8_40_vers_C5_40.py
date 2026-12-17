from django.db import migrations


def deplace_B8_40_vers_C5_40(apps, schema_editor):
    # Le taux de rotation du personnel passe de B8 à C5.
    # Les indicateurs non pertinents ne sont pas repris car cette possibilité n'existe plus.
    Indicateur = apps.get_model("vsme", "Indicateur")
    for indicateur in Indicateur.objects.filter(schema_id="B8-40"):
        data = indicateur._data or {}
        if data.get("non_pertinent") or not data.get("taux_rotation_personnel"):
            continue
        indicateur.schema_id = "C5-40"
        indicateur.save(update_fields=["schema_id"])


class Migration(migrations.Migration):

    dependencies = [
        ("vsme", "0005_convertit_B7_38_ab_en_pourcentage"),
    ]

    operations = [
        migrations.RunPython(deplace_B8_40_vers_C5_40, migrations.RunPython.noop),
    ]
