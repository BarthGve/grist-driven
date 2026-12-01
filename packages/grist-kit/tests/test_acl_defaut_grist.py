"""Droit non tranché : le simulateur suit la règle par défaut de Grist (`DEFAULT_RULE_SET` de grist-core)."""

import types

import pytest

import schema_helpers
from grist_kit.testing.acl import droits_non_tranches, permis
from grist_kit.testing.formules import Base


def _regles(repli):
    return types.SimpleNamespace(
        RESOURCES=[{"key": "default", "tableId": "*", "colIds": "*"}, {"key": "docs", "tableId": "DOCS", "colIds": "*"}],
        USER_ATTRIBUTES=[],
        RULES=[
            {"resource_key": "docs", "rulePos": 1, "permissionsText": "+CRUD", "aclFormula": 'user.Access == "owners"'},
            {"resource_key": "docs", "rulePos": 2, "permissionsText": repli, "aclFormula": ""},
        ])


def _p(regles, droit, acces):
    return permis(Base(schema_helpers, PERSONNES=[], DOCS=[]), regles, "a@exemple.test", "DOCS", droit, acces=acces)


@pytest.mark.parametrize("droit", "CUD")
def test_repli_plus_r_seul_laisse_cud_aux_editeurs(droit):
    # Le défaut du gabarit 0.3.0 : `+R` ne tranche que la lecture, Grist accorde le reste aux éditeurs.
    assert _p(_regles("+R"), droit, "editors")
    assert not _p(_regles("+R"), droit, "viewers")


@pytest.mark.parametrize("droit", "CUD")
def test_repli_complet_refuse_cud(droit):
    assert not _p(_regles("+R-CUD"), droit, "editors")
    assert _p(_regles("+R-CUD"), "R", "editors")


def test_defaut_selon_le_niveau_d_acces():
    sans = types.SimpleNamespace(RESOURCES=[], RULES=[], USER_ATTRIBUTES=[])
    assert all(_p(sans, d, "owners") and _p(sans, d, "editors") for d in "CRUDS")
    assert _p(sans, "R", "viewers") and not any(_p(sans, d, "viewers") for d in "CUDS")
    assert not any(_p(sans, d, None) for d in "CRUDS")


def test_droits_non_tranches_detecte_le_repli_incomplet():
    assert droits_non_tranches(_regles("+R")) == {"DOCS": "CUD"}
    assert droits_non_tranches(_regles("+R-CUD")) == {}
    assert droits_non_tranches(_regles("-CUD+R")) == {}


def test_droits_non_tranches_compte_la_regle_de_toutes_les_tables():
    regles = _regles("+R")
    regles.RULES = regles.RULES + [{"resource_key": "default", "rulePos": 1, "permissionsText": "-CUD", "aclFormula": ""}]
    assert droits_non_tranches(regles) == {}


def test_droits_non_tranches_ignore_formule_et_colonnes():
    regles = types.SimpleNamespace(
        RESOURCES=[{"key": "docs", "tableId": "DOCS", "colIds": "*"}, {"key": "sec", "tableId": "DOCS", "colIds": "secret"}],
        USER_ATTRIBUTES=[],
        RULES=[{"resource_key": "docs", "rulePos": 1, "permissionsText": "+R-CUD", "aclFormula": "user.Email != ''"},
               {"resource_key": "sec", "rulePos": 1, "permissionsText": "-R", "aclFormula": ""}])
    # Une règle à condition ne tranche pas pour tout le monde ; une ressource de colonne n'est pas une table.
    assert droits_non_tranches(regles) == {"DOCS": "CRUD"}
