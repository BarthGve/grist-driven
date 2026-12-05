"""Isole les tests du dépôt git qui les lance.

Sous un hook git (le pre-commit d'un worktree lance pytest), GIT_DIR, GIT_INDEX_FILE… sont exportés : un test qui
lance `git init` ou `git -C <dossier temporaire>` agirait alors sur le vrai dépôt (jusqu'à poser core.bare=true
dans sa configuration commune). Chaque test les voit retirées.
"""
import os

import pytest


@pytest.fixture(autouse=True)
def _sans_variables_git(monkeypatch):
    for nom in [n for n in os.environ if n.startswith("GIT_")]:
        monkeypatch.delenv(nom, raising=False)
