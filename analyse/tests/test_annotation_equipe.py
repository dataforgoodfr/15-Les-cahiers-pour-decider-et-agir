"""Le mode équipe : tout l'outil, sur toutes les interfaces, derrière le proxy."""

import argparse

import annotation.__main__ as annotation


def test_equipe_ecoute_sur_toutes_les_interfaces(monkeypatch):
    vus = []
    monkeypatch.setenv("PORT", "9123")
    monkeypatch.setattr(
        annotation,
        "servir_complet",
        lambda args, hote, navigateur=True: vus.append(
            (args.port, hote, navigateur)
        ),
    )
    annotation.en_equipe(argparse.Namespace(port=8765))
    assert vus == [(9123, "0.0.0.0", False)]
