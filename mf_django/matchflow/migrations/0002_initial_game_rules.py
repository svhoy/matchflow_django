# Generated migration to create initial GameRules data

from django.db import migrations


def create_initial_rules(apps, schema_editor):
    """
    Erstelle die Standard-Spielregeln:
    - 21er Regel (Standard)
    - 15er Regel
    """
    GameRules = apps.get_model("matchflow", "GameRules")
    
    # Erstelle 21er Regeln (Standard/Active)
    GameRules.objects.create(
        name="Badminton 21er (Standard)",
        description="Standard Badminton Regeln: 21 Punkte zum Gewinnen, max. 30 Punkte, 2er Vorsprung",
        min_points_to_win=21,
        max_points_deuce=30,
        min_point_difference=2,
        is_active=True,
    )
    
    # Erstelle 15er Regeln
    GameRules.objects.create(
        name="Badminton 15er",
        description="Badminton mit 15 Punkten: 15 Punkte zum Gewinnen, max. 20 Punkte, 2er Vorsprung",
        min_points_to_win=15,
        max_points_deuce=20,
        min_point_difference=2,
        is_active=False,
    )


def reverse_initial_rules(apps, schema_editor):
    """Entferne die Initial-Daten wenn Migration rückgängig gemacht wird"""
    GameRules = apps.get_model("matchflow", "GameRules")
    GameRules.objects.filter(name__in=[
        "Badminton 21er (Standard)",
        "Badminton 15er"
    ]).delete()


class Migration(migrations.Migration):

    dependencies = [
        ("matchflow", "0001_initial"),
    ]

    operations = [
        migrations.RunPython(create_initial_rules, reverse_initial_rules),
    ]
