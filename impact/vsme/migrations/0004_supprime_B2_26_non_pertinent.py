from django.db import migrations


def supprime_B2_26_non_pertinent(apps, schema_editor):
    # L'indicateur B2-26 ne peut plus être non pertinent : il redevient "à compléter"
    Indicateur = apps.get_model("vsme", "Indicateur")
    Indicateur.objects.filter(schema_id="B2-26", _data__non_pertinent=True).delete()


class Migration(migrations.Migration):

    dependencies = [
        ("vsme", "0003_rename_data_indicateur__data"),
    ]

    operations = [
        migrations.RunPython(supprime_B2_26_non_pertinent, migrations.RunPython.noop),
    ]
