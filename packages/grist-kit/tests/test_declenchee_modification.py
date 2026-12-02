"""Formules déclenchées à chaque modification (`declenchee: "modification"`, recalcWhen 2 de Grist).

Cas d'usage : garder l'auteur et l'heure de la dernière modification d'une ligne, calculés par Grist lui-même.
"""

import datetime as dt
from types import SimpleNamespace

import pytest

from grist_kit.apply_schema import appliquer as appliquer_schema, declenchement
from grist_kit.maj_formules import appliquer as maj_formules
from grist_kit.testing.acl import permis
from grist_kit.testing.faux_grist import ClientFactice
from grist_kit.testing.formules import Base

MAINTENANT = dt.datetime(2030, 3, 4, 12, 0, tzinfo=dt.timezone.utc)

SCHEMA = SimpleNamespace(
    TABLES=[
        {"id": "NOTES", "label": "Notes", "columns": [
            {"id": "texte", "type": "Text", "label": "Texte"},
            {"id": "statut", "type": "Choice", "label": "Statut", "choices": ["ouverte", "close"]},
            {"id": "cree_par", "type": "Text", "label": "Créée par", "formula": "user.Email", "declenchee": True},
            {"id": "cree_le", "type": "DateTime:Europe/Paris", "label": "Créée le", "formula": "NOW()",
             "declenchee": "creation"},
            {"id": "modifie_par", "type": "Text", "label": "Modifiée par", "formula": "user.Email",
             "declenchee": "modification"},
            {"id": "modifie_le", "type": "DateTime:Europe/Paris", "label": "Modifiée le", "formula": "NOW()",
             "declenchee": "modification"},
            # Trace d'un passage d'état : la formule garde sa valeur (`value`) sauf au premier passage à « close ».
            {"id": "close_par", "type": "Text", "label": "Close par", "declenchee": "modification",
             "formula": 'user.Email if $statut == "close" and not value else (value or "")'},
        ]},
    ],
    colonnes_auto_referentes=lambda: [],
)


# --- apply_schema ---------------------------------------------------------------------------------------------

def test_mode_modification_ecrit_recalcwhen_2():
    client = ClientFactice()
    appliquer_schema(client, SCHEMA)
    f = client.payloads["NOTES.modifie_par"]["fields"]
    assert f["isFormula"] is False and f["recalcWhen"] == 2 and f["formula"] == "user.Email"


@pytest.mark.parametrize("col", ["cree_par", "cree_le"])
def test_creation_ecrit_recalcwhen_0(col):
    client = ClientFactice()
    appliquer_schema(client, SCHEMA)
    f = client.payloads[f"NOTES.{col}"]["fields"]
    assert f["isFormula"] is False and f["recalcWhen"] == 0


def test_colonne_calculee_sans_recalcwhen():
    schema = SimpleNamespace(TABLES=[{"id": "T", "label": "T", "columns": [
        {"id": "x", "type": "Text", "label": "X", "formula": "1", "declenchee": False}]}],
        colonnes_auto_referentes=lambda: [])
    client = ClientFactice()
    appliquer_schema(client, schema)
    f = client.payloads["T.x"]["fields"]
    assert f["isFormula"] is True and "recalcWhen" not in f


@pytest.mark.parametrize("valeur", ["modif", "Modification", 2, "creation "])
def test_mode_inconnu_refuse(valeur):
    with pytest.raises(ValueError, match="declenchee"):
        declenchement({"id": "x", "declenchee": valeur})
    schema = SimpleNamespace(TABLES=[{"id": "T", "label": "T", "columns": [
        {"id": "x", "type": "Text", "label": "X", "formula": "1", "declenchee": valeur}]}],
        colonnes_auto_referentes=lambda: [])
    client = ClientFactice()
    with pytest.raises(ValueError):
        appliquer_schema(client, schema)
    assert client.ecritures() == []          # refusé avant d'écrire, pas même la table
    with pytest.raises(ValueError):
        maj_formules(_document(), schema)


# --- maj_formules ---------------------------------------------------------------------------------------------

def _document():
    client = ClientFactice()
    appliquer_schema(client, SCHEMA)
    return client


def test_maj_realigne_le_mode_de_declenchement():
    client = _document()
    client.champs["NOTES.modifie_par"]["recalcWhen"] = 0      # colonne créée avant le mode « modification »
    client.champs["NOTES.cree_le"]["recalcWhen"] = 2          # réglée à la main sur « à chaque modification »
    rapport = maj_formules(client, SCHEMA)
    assert sorted(rapport["mises_a_jour"]) == ["NOTES.cree_le", "NOTES.modifie_par"]
    assert client.champs["NOTES.modifie_par"]["recalcWhen"] == 2
    assert client.champs["NOTES.cree_le"]["recalcWhen"] == 0
    assert client.champs["NOTES.modifie_par"]["isFormula"] is False


def test_maj_recalcwhen_absent_vaut_creation():
    client = _document()
    del client.champs["NOTES.cree_par"]["recalcWhen"]
    del client.champs["NOTES.modifie_le"]["recalcWhen"]
    rapport = maj_formules(client, SCHEMA)
    assert rapport["mises_a_jour"] == ["NOTES.modifie_le"]


def test_maj_dry_run_et_idempotence():
    client = _document()
    client.champs["NOTES.modifie_le"]["recalcWhen"] = 0
    avant = len(client.ecritures())
    assert maj_formules(client, SCHEMA, dry_run=True)["mises_a_jour"] == ["NOTES.modifie_le"]
    assert len(client.ecritures()) == avant and client.champs["NOTES.modifie_le"]["recalcWhen"] == 0
    maj_formules(client, SCHEMA)
    avant = len(client.ecritures())
    assert maj_formules(client, SCHEMA)["mises_a_jour"] == []
    assert len(client.ecritures()) == avant


def test_maj_colonne_calculee_dans_le_document_reste_divergente():
    client = _document()
    client.champs["NOTES.modifie_par"].update(isFormula=True, recalcWhen=0)
    rapport = maj_formules(client, SCHEMA)
    assert [d.split(" :")[0] for d in rapport["divergentes"]] == ["NOTES.modifie_par"]
    assert client.champs["NOTES.modifie_par"]["recalcWhen"] == 0


# --- moteur de formules en mémoire ----------------------------------------------------------------------------

def _base():
    return Base(SCHEMA, maintenant=MAINTENANT, NOTES=[{
        "texte": "a", "statut": "ouverte", "cree_par": "auteur@exemple.test", "cree_le": MAINTENANT,
        "modifie_par": "auteur@exemple.test", "modifie_le": MAINTENANT, "close_par": ""}])


def test_creation_calcule_toutes_les_formules_declenchees():
    _, ligne = _base().avec("NOTES", par="neuf@exemple.test", texte="b", statut="ouverte")
    assert ligne.cree_par == ligne.modifie_par == "neuf@exemple.test"
    assert ligne.cree_le == ligne.modifie_le == MAINTENANT
    assert ligne.close_par == ""


def test_modification_ne_recalcule_que_le_mode_modification():
    plus_tard = Base(SCHEMA, maintenant=MAINTENANT + dt.timedelta(hours=1))
    plus_tard._lignes = _base()._lignes
    _, ligne = plus_tard.avec("NOTES", 1, par="autre@exemple.test", texte="a2")
    assert ligne.modifie_par == "autre@exemple.test"
    assert ligne.modifie_le == MAINTENANT + dt.timedelta(hours=1)
    assert ligne.cree_par == "auteur@exemple.test" and ligne.cree_le == MAINTENANT


def test_passage_d_etat_trace_une_seule_fois():
    base, ligne = _base().avec("NOTES", 1, par="cloture@exemple.test", statut="close")
    assert ligne.close_par == "cloture@exemple.test"
    _, ligne = base.avec("NOTES", 1, par="suivant@exemple.test", texte="relu")
    assert ligne.close_par == "cloture@exemple.test" and ligne.modifie_par == "suivant@exemple.test"


def test_valeur_explicite_l_emporte_comme_dans_grist():
    # C'est la faille qu'une règle d'accès doit fermer : sans verrou, le client choisit l'auteur.
    _, ligne = _base().avec("NOTES", 1, par="autre@exemple.test", texte="x", modifie_par="faux@exemple.test")
    assert ligne.modifie_par == "faux@exemple.test"


def test_sans_par_le_mode_modification_est_exige():
    with pytest.raises(ValueError, match="par="):
        _base().avec("NOTES", 1, texte="x")
    with pytest.raises(ValueError, match="modifie_par"):
        _base().avec("NOTES", texte="x")


def test_sans_par_rien_n_est_exige_si_toutes_les_colonnes_sont_fournies():
    _, ligne = _base().avec("NOTES", 1, texte="x", modifie_par="m@exemple.test", modifie_le=MAINTENANT,
                            close_par="")
    assert ligne.modifie_par == "m@exemple.test"


def test_table_sans_mode_modification_inchangee_sans_par():
    # Comportement d'avant : les formules déclenchées à la création ne sont pas calculées sans `par`.
    schema = SimpleNamespace(TABLES=[{"id": "T", "label": "T", "columns": [
        {"id": "x", "type": "Text", "label": "X"},
        {"id": "auteur", "type": "Text", "label": "Auteur", "formula": "user.Email", "declenchee": True}]}])
    _, ligne = Base(schema).avec("T", x="1")
    assert ligne.auteur == ""


# --- verrou par règle d'accès ----------------------------------------------------------------------------------

REGLES = SimpleNamespace(
    RESOURCES=[
        {"key": "default", "tableId": "*", "colIds": "*"},
        {"key": "notes", "tableId": "NOTES", "colIds": "*"},
        {"key": "trace", "tableId": "NOTES", "colIds": "modifie_par,modifie_le,close_par,cree_par,cree_le"},
    ],
    RULES=[
        # Colonnes de trace : aucune valeur envoyée par un client non propriétaire. Les valeurs calculées par Grist
        # (actions indirectes) ne passent pas par les règles d'accès.
        {"resource_key": "trace", "rulePos": 1, "permissionsText": "+CU", "aclFormula": 'user.Access == "owners"'},
        {"resource_key": "trace", "rulePos": 2, "permissionsText": "-CU", "aclFormula": ""},
        {"resource_key": "notes", "rulePos": 1, "permissionsText": "+CRUD",
         "aclFormula": "newRec.modifie_par == user.Email or not newRec"},
        {"resource_key": "notes", "rulePos": 2, "permissionsText": "+R-CUD", "aclFormula": ""},
    ],
    USER_ATTRIBUTES=[],
)


def test_regle_lit_l_auteur_calcule_par_grist():
    base = _base()
    _, apres = base.avec("NOTES", 1, par="autre@exemple.test", texte="x")
    assert permis(base, REGLES, "autre@exemple.test", "NOTES", "U", rec=base.ligne("NOTES", 1), apres=apres)


def test_auteur_force_refuse_par_la_regle_de_ligne():
    base = _base()
    _, apres = base.avec("NOTES", 1, par="autre@exemple.test", texte="x", modifie_par="faux@exemple.test")
    assert not permis(base, REGLES, "autre@exemple.test", "NOTES", "U", rec=base.ligne("NOTES", 1), apres=apres)


@pytest.mark.parametrize("colonne", ["modifie_le", "modifie_par", "close_par", "cree_le"])
def test_colonne_de_trace_verrouillee_pour_un_editeur(colonne):
    base = _base()
    for droit in "CU":
        assert not permis(base, REGLES, "autre@exemple.test", "NOTES", droit, colonne=colonne)
        assert permis(base, REGLES, "proprio@exemple.test", "NOTES", droit, colonne=colonne, acces="owners")
