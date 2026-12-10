"""Donne aux éditeurs et modérateurs les droits de gestion des idées.

Les groupes `Editors` et `Moderators` reçoivent les quatre permissions
(`view_idee`, `add_idee`, `change_idee`, `delete_idee`) pour utiliser le
snippet « Idées » (#233) ainsi que l'atelier de découpage des contributions
(#291) dans l'administration Wagtail.

Sur une base neuve, Django ne crée les permissions qu'après toutes les
migrations (signal `post_migrate`) : on les crée donc ici si elles manquent,
sur le modèle de `cms/migrations/0004_droits_thematiques.py`.
"""

from django.db import migrations

GROUPES = ["Editors", "Moderators"]
ACTIONS = ["view", "add", "change", "delete"]


def permissions_idee(apps):
    """Renvoie les permissions accordées sur `Idee`, créées si elles manquent."""
    ContentType = apps.get_model("contenttypes", "ContentType")
    Permission = apps.get_model("auth", "Permission")
    type_contenu, _ = ContentType.objects.get_or_create(
        app_label="cahiers", model="idee"
    )
    return [
        Permission.objects.get_or_create(
            content_type=type_contenu,
            codename=f"{action}_idee",
            defaults={"name": f"Can {action} idée"},
        )[0]
        for action in ACTIONS
    ]


def accorder(apps, schema_editor):
    """Ajoute les permissions `Idee` aux groupes éditoriaux."""
    Group = apps.get_model("auth", "Group")
    permissions = permissions_idee(apps)
    for groupe in Group.objects.filter(name__in=GROUPES):
        groupe.permissions.add(*permissions)


def retirer(apps, schema_editor):
    """Retire ces permissions aux groupes, sans supprimer les permissions."""
    Group = apps.get_model("auth", "Group")
    permissions = permissions_idee(apps)
    for groupe in Group.objects.filter(name__in=GROUPES):
        groupe.permissions.remove(*permissions)


class Migration(migrations.Migration):
    dependencies = [
        ("cms", "0004_droits_thematiques"),
        ("cahiers", "0007_idee_clef"),
        # Crée les groupes Editors et Moderators.
        ("wagtailcore", "0002_initial_data"),
    ]

    operations = [migrations.RunPython(accorder, retirer)]
