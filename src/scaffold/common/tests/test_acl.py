from grist_kit import apply_acl
from grist_kit.testing.acl import droits_non_tranches, permis
from grist_kit.testing.faux_grist import ClientFactice
from grist_kit.testing.formules import Base

from {{package}} import acl_rules, schema


def _base():
    return Base(schema, EXEMPLES=[{"titre": "A"}])


def test_proprietaire_supprime_lecteur_non():
    base = _base()
    ligne = base.ligne("EXEMPLES", 1)
    assert permis(base, acl_rules, "a@exemple.test", "EXEMPLES", "D", rec=ligne, acces="owners")
    assert permis(base, acl_rules, "b@exemple.test", "EXEMPLES", "R", rec=ligne, acces="editors")
    for droit in "CUD":   # un éditeur non propriétaire ne crée, ne modifie ni ne supprime
        assert not permis(base, acl_rules, "b@exemple.test", "EXEMPLES", droit, rec=ligne, acces="editors")


def test_chaque_droit_est_tranche():
    # Un droit non tranché retombe sur le défaut de Grist (tout aux éditeurs) : aucune table ne doit en laisser.
    assert droits_non_tranches(acl_rules) == {}


def test_acl_dry_run_ne_leve_rien():
    apply_acl.appliquer(ClientFactice(), acl_rules, dry_run=True)
