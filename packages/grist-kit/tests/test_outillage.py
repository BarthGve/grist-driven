"""Outillage d'exploitation : environnement par branche, clé, sauvegarde, hôtes externes, SRI. Aucun accès réseau."""

import json
import logging
import os
import subprocess
import sys
import time

import pytest

from grist_kit import __main__ as cli
from grist_kit import environnement as ge
from grist_kit import hotes, sauvegarde, sri
from grist_kit.client import GristClient

ENV = {"GRIST_DOC_ID_PREPROD": "docPreprod", "GRIST_DOC_ID_PRODUCTION": "docProd", "GRIST_DOC_ID": "docRecette"}
OK = lambda racine: None  # noqa: E731


def choisir(niveau, branche, env=ENV, version=OK, var_heritee=None):
    return ge.choisir(niveau, branche, env, ".", version, var_heritee)


# --- choix du niveau -------------------------------------------------------

def test_auto_suit_la_branche():
    assert choisir("auto", "next") == ("preprod", "docPreprod")
    assert choisir("auto", "main") == ("production", "docProd")


@pytest.mark.parametrize("niveau,branche", [("auto", "feat/x"), ("production", "next"), ("preprod", "main"), ("x", "main")])
def test_refuse_une_mauvaise_branche(niveau, branche):
    with pytest.raises(ge.Refus):
        choisir(niveau, branche)


@pytest.mark.parametrize("niveau,branche,cle,autre", [
    ("preprod", "next", "GRIST_DOC_ID_PREPROD", "GRIST_DOC_ID_PRODUCTION"),
    ("preprod", "next", "GRIST_DOC_ID_PREPROD", "GRIST_DOC_ID"),
    ("production", "main", "GRIST_DOC_ID_PRODUCTION", "GRIST_DOC_ID_PREPROD"),
    ("production", "main", "GRIST_DOC_ID_PRODUCTION", "GRIST_DOC_ID")])
def test_refuse_un_document_partage_entre_niveaux(niveau, branche, cle, autre):
    with pytest.raises(ge.Refus, match="propre document") as e:
        choisir(niveau, branche, {**ENV, cle: ENV[autre]})
    assert ENV[autre] not in str(e.value)


@pytest.mark.parametrize("valeur", [None, "", "  "])
def test_identifiant_absent_refuse(valeur):
    with pytest.raises(ge.Refus, match="absent"):
        choisir("preprod", "next", {**ENV, "GRIST_DOC_ID_PREPROD": valeur})


def test_production_par_la_variable_historique():
    env = {"GRIST_DOC_ID_PREPROD": "docPreprod", "GRIST_DOC_ID_HISTO": "docProd"}
    assert choisir("production", "main", env, var_heritee="GRIST_DOC_ID_HISTO") == ("production", "docProd")
    with pytest.raises(ge.Refus):
        choisir("production", "main", env)
    with pytest.raises(ge.Refus):
        choisir("preprod", "next", {**env, "GRIST_DOC_ID_PREPROD": "docProd"}, var_heritee="GRIST_DOC_ID_HISTO")


def test_version_refusee_bloque_la_production_seulement():
    def non(racine):
        raise ge.Refus("version")
    with pytest.raises(ge.Refus):
        choisir("production", "main", version=non)
    assert choisir("preprod", "next", version=non)[0] == "preprod"


def test_production_exige_version_et_changelog(tmp_path):
    with pytest.raises(ge.Refus):
        ge.verifier_version(tmp_path, git=lambda *a: "")
    (tmp_path / "VERSION").write_text("1.2.0\n")
    (tmp_path / "CHANGELOG.md").write_text("## [1.2.0] - à publier\n")
    with pytest.raises(ge.Refus, match="CHANGELOG"):
        ge.verifier_version(tmp_path, git=lambda *a: "")
    (tmp_path / "CHANGELOG.md").write_text("## [1.2.0] - 2026-11-29\n")
    ge.verifier_version(tmp_path, git=lambda *a: "")
    with pytest.raises(ge.Refus, match="inchangée"):  # fusion dont le premier parent portait la même VERSION
        ge.verifier_version(tmp_path, git=lambda racine, *a: "x" if a[0] == "rev-parse" else "1.2.0")


# --- clé et lancement ------------------------------------------------------

class Resultat:
    def __init__(self, code, sortie=""):
        self.returncode, self.stdout = code, sortie


def test_cle_trousseau(monkeypatch):
    monkeypatch.setattr(ge.sys, "platform", "darwin")
    vu = []
    assert ge.cle_trousseau(lambda cmd, **k: vu.append(cmd) or Resultat(0, "cle\n")) == "cle"
    assert vu[0] == ["security", "find-generic-password", "-s", "grist-api-key", "-w"]
    assert ge.cle_trousseau(lambda *a, **k: Resultat(44)) == ""
    monkeypatch.setattr(ge.sys, "platform", "linux")
    assert ge.cle_trousseau(lambda *a, **k: Resultat(0, "cle")) == ""


@pytest.mark.parametrize("cmd,attendu", [(["x", "--dry-run"], False), (["x", "--check"], False), (["x"], True), ([], False)])
def test_detection_ecriture(cmd, attendu):
    assert ge.ecrit(cmd) is attendu


def depot(tmp_path, branche, config=None):
    subprocess.run(["git", "init", "-q", "-b", branche, str(tmp_path)], check=True)
    subprocess.run(["git", "-C", str(tmp_path), "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q",
                    "--allow-empty", "-m", "init"], check=True)
    (tmp_path / "VERSION").write_text("0.2.0\n")
    (tmp_path / "CHANGELOG.md").write_text("## [0.2.0] - 2026-11-29\n")
    (tmp_path / ".env").write_text("GRIST_DOC_ID_PREPROD=docPreprod\nGRIST_DOC_ID_PRODUCTION=docProd\n")
    if config is not None:
        (tmp_path / ".grist-driven.json").write_text(json.dumps(config))
    return tmp_path


def lancer(racine, argv, **k):
    return ge.main(argv, racine=racine, environ={"PATH": os.environ["PATH"]}, **k)


def test_production_sauvegarde_avant_ecriture(tmp_path, capsys):
    racine = depot(tmp_path, "main", {"app": "demo"})
    appels, sortie = [], tmp_path / "env.txt"
    cmd = [sys.executable, "-c", f"import os;open({str(sortie)!r},'w').write(os.environ['GRIST_DOC_ID']+'|'+os.environ['GRIST_API_KEY'])"]
    code = lancer(racine, ["production", "--"] + cmd, trousseau=lambda: "cleSecrete",
                  sauvegarder=lambda *a: appels.append(a) or "x.grist")
    assert code == 0
    assert appels == [("demo", "production", "docProd", "cleSecrete", None)]
    assert sortie.read_text() == "docProd|cleSecrete"
    err = capsys.readouterr().err
    assert "cleSecrete" not in err and "docProd" not in err


def test_app_et_variable_historique_en_options(tmp_path):
    racine = depot(tmp_path, "main")
    (racine / ".env").write_text("GRIST_DOC_ID_PREPROD=docPreprod\nGRIST_DOC_ID_HISTO=docProd\n")
    appels, sortie = [], tmp_path / "h.txt"
    cmd = [sys.executable, "-c", f"import os;open({str(sortie)!r},'w').write(os.environ['GRIST_DOC_ID_HISTO'])"]
    code = lancer(racine, ["--app", "autre_app", "--var-heritee", "GRIST_DOC_ID_HISTO", "production", "--"] + cmd,
                  trousseau=lambda: "k", sauvegarder=lambda *a: appels.append(a[0]) or "x")
    assert code == 0 and appels == ["autre_app"] and sortie.read_text() == "docProd"


def test_variable_historique_dans_la_configuration(tmp_path):
    racine = depot(tmp_path, "main", {"app": "demo", "doc_id_herite": "GRIST_DOC_ID_HISTO"})
    (racine / ".env").write_text("GRIST_DOC_ID_PREPROD=docPreprod\nGRIST_DOC_ID_HISTO=docProd\n")
    assert lancer(racine, ["production"], trousseau=lambda: "k") == 0


def test_production_annulee_si_la_sauvegarde_echoue(tmp_path):
    racine, temoin = depot(tmp_path, "main"), tmp_path / "lance"

    def echec(*a):
        raise RuntimeError("réseau")

    code = lancer(racine, ["production", "--", sys.executable, "-c", f"open({str(temoin)!r},'w')"],
                  trousseau=lambda: "k", sauvegarder=echec)
    assert code == 1 and not temoin.exists()


def test_pas_de_sauvegarde_en_simulation_ni_en_preprod(tmp_path):
    racine, appels = depot(tmp_path, "main"), []
    assert lancer(racine, ["production", "--", sys.executable, "-c", "pass", "--dry-run"], trousseau=lambda: "k",
                  sauvegarder=lambda *a: appels.append(a)) == 0
    subprocess.run(["git", "-C", str(racine), "checkout", "-q", "-b", "next"], check=True)
    assert lancer(racine, ["auto", "--", sys.executable, "-c", "pass"], trousseau=lambda: "k",
                  sauvegarder=lambda *a: appels.append(a)) == 0
    assert appels == []


def test_cle_de_repli_dans_env(tmp_path):
    racine = depot(tmp_path, "next")
    (racine / ".env").write_text("GRIST_DOC_ID_PREPROD=docPreprod\nGRIST_API_KEY=cleEnv\n")
    sortie = tmp_path / "k.txt"
    cmd = [sys.executable, "-c", f"import os;open({str(sortie)!r},'w').write(os.environ['GRIST_API_KEY'])"]
    assert lancer(racine, ["auto", "--"] + cmd, trousseau=lambda: "") == 0 and sortie.read_text() == "cleEnv"


def test_option_doc_refusee(tmp_path):
    racine = depot(tmp_path, "next")
    assert lancer(racine, ["auto", "--", "x", "--doc", "y"], trousseau=lambda: "k") == 1
    assert lancer(racine, ["auto", "--", "x", "--doc=y"], trousseau=lambda: "k") == 1


def test_commande_refusee_sans_cle(tmp_path):
    assert lancer(depot(tmp_path, "next"), ["auto", "--", "true"], trousseau=lambda: "") == 1


def test_refus_sans_rien_afficher(tmp_path, capsys):
    racine = depot(tmp_path, "feat/x")
    (racine / ".env").write_text("GRIST_DOC_ID_PREPROD=secretpre\n")
    assert lancer(racine, ["preprod"], trousseau=lambda: "secretcle") == 1
    sortie = capsys.readouterr()
    assert "secret" not in sortie.out + sortie.err


def test_cli_passe_par_env(tmp_path):
    racine = depot(tmp_path, "feat/x")
    assert cli.main(["env", "auto"], racine=racine) == 1  # branche sans environnement


# --- sauvegarde ------------------------------------------------------------

class Reponse:
    def __init__(self, contenu, statut=200):
        self.content, self.statut = contenu, statut

    def raise_for_status(self):
        if self.statut >= 400:
            raise RuntimeError(self.statut)


class Session:
    def __init__(self, reponse):
        self.reponse, self.appels = reponse, []

    def get(self, url, headers, timeout):
        self.appels.append((url, headers))
        return self.reponse


GRIST = b"SQLite format 3\x00" + b"\x00" * 200


def test_sauvegarde_ecrit_un_fichier_prive(tmp_path):
    session = Session(Reponse(GRIST))
    chemin = sauvegarde.sauvegarder("app", "production", "docProd", "k", "https://h/o/docs/api/", session=session,
                                    environ={"GRIST_SAUVEGARDES": str(tmp_path)})
    assert chemin.parent == tmp_path / "app" and chemin.read_bytes() == GRIST
    assert oct(chemin.stat().st_mode & 0o777) == "0o600"
    assert oct((tmp_path / "app").stat().st_mode & 0o777) == "0o700"
    assert session.appels[0][0] == "https://h/o/docs/api/docs/docProd/download"


def test_sauvegarde_refuse_une_reponse_qui_n_est_pas_un_document(tmp_path):
    for reponse in (Reponse(b"<html>" * 50), Reponse(b"SQLite format 3"), Reponse(GRIST, 403)):
        with pytest.raises((ValueError, RuntimeError)):
            sauvegarde.sauvegarder("app", "production", "d", "k", session=Session(reponse),
                                   environ={"GRIST_SAUVEGARDES": str(tmp_path)})
    assert not list((tmp_path / "app").glob("*.grist"))


def test_dossier_par_defaut():
    assert sauvegarde.dossier("x", {}).parts[-3:] == ("Developpeur", "0_Grsit_sauvegardes", "x")


def test_purge_au_dela_de_90_jours(tmp_path):
    vieux, recent = tmp_path / "a.grist", tmp_path / "b.grist"
    vieux.write_bytes(b"x"), recent.write_bytes(b"x")
    os.utime(vieux, (time.time() - 91 * 86400,) * 2)
    assert sauvegarde.purger(tmp_path) == ["a.grist"] and recent.exists()


def test_sauvegarde_manuelle_exige_env(tmp_path):
    assert sauvegarde.main([], racine=tmp_path, environ={}) == 1


# --- hôtes externes --------------------------------------------------------

def test_hotes_externes_detectes(tmp_path):
    (tmp_path / "w.html").write_text(
        '<script src="https://grist.numerique.gouv.fr/grist-plugin-api.js"></script>\n'
        '<script src="https://docs.getgrist.com/grist-plugin-api.js"></script>\n'
        '<link rel="stylesheet" href="https://cdn.jsdelivr.net/x.css">\n'
        '<a href="https://github.com/x">lien autorisé</a>\n')
    trouves = hotes.ecarts(tmp_path, ["w.html"])
    assert len(trouves) == 2
    assert all("grist.numerique.gouv.fr" not in t and "github.com" not in t for t in trouves)


def test_sri_tolere_sauf_pour_l_api_grist(tmp_path):
    (tmp_path / "w.html").write_text(
        '<link rel="stylesheet" href="https://cdn.jsdelivr.net/npm/@gouvfr/dsfr@1.14.4/dist/core/core.min.css" '
        'integrity="sha384-abc+/=" crossorigin="anonymous">\n'
        '<script src="https://docs.getgrist.com/grist-plugin-api.js" integrity="sha384-abc" crossorigin="anonymous"></script>\n'
        '<script type="module" src="https://cdn.jsdelivr.net/x.js" integrity="sha384-abc"></script>\n'
        '<img src="https://exemple.fr/logo.png">\n'
        '<style>@import url("https://fonts.example/x.css");</style>\n')
    trouves = hotes.ecarts(tmp_path, ["w.html"])
    assert len(trouves) == 4
    assert not any("core.min.css" in t for t in trouves)


def test_verifier_hotes_en_ligne_de_commande(tmp_path):
    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True)
    (tmp_path / "w.html").write_text('<img src="https://grist.exemple.org/logo.png">\n')
    (tmp_path / "docs").mkdir()
    (tmp_path / "docs" / "d.html").write_text('<img src="https://ailleurs.fr/x.png">\n')  # dossier exclu
    subprocess.run(["git", "-C", str(tmp_path), "add", "."], check=True)
    assert cli.main(["verifier-hotes"], racine=tmp_path) == 1
    assert cli.main(["verifier-hotes", "--hote", "grist.exemple.org"], racine=tmp_path) == 0


# --- SRI DSFR --------------------------------------------------------------

PAGE = ('<link rel="stylesheet" href="https://cdn.jsdelivr.net/npm/@gouvfr/dsfr@1.14/dist/dsfr.min.css">\n'
        '<script type="module" src="https://cdn.jsdelivr.net/npm/@gouvfr/dsfr@1.14.0/dist/dsfr.module.min.js"></script>\n')


def test_poser_sri_epingle_et_reste_idempotent():
    carte = sri.carte_dsfr()
    nouveau, n = sri.reecrire(PAGE, carte)
    assert n == 2 and "@1.14.4/dist/dsfr.min.css" in nouveau and "@1.14/" not in nouveau
    assert f'integrity="{carte["dsfr.min.css"]}" crossorigin="anonymous"' in nouveau
    assert sri.reecrire(nouveau, carte) == (nouveau, 2)


def test_poser_sri_refuse_un_fichier_inconnu():
    with pytest.raises(ValueError, match="inconnu"):
        sri.reecrire('<script src="https://cdn.jsdelivr.net/npm/@gouvfr/dsfr@1.14.4/dist/absent.js"></script>')
    with pytest.raises(ValueError, match="hors 1.14"):
        sri.reecrire('<script src="https://cdn.jsdelivr.net/npm/@gouvfr/dsfr@1.12.1/dist/dsfr.min.css"></script>')


def test_poser_sri_en_ligne_de_commande(tmp_path):
    (tmp_path / "w.html").write_text(PAGE)
    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True)
    subprocess.run(["git", "-C", str(tmp_path), "add", "."], check=True)
    assert cli.main(["poser-sri", "--check", "w.html"], racine=tmp_path) == 1
    assert cli.main(["verifier-hotes"], racine=tmp_path) == 1
    assert cli.main(["poser-sri", "w.html"], racine=tmp_path) == 0
    assert cli.main(["poser-sri", "--check", "w.html"], racine=tmp_path) == 0
    assert cli.main(["verifier-hotes"], racine=tmp_path) == 0


def test_client_ne_journalise_pas_l_identifiant(caplog):
    with caplog.at_level(logging.INFO):
        GristClient(api_key="k", doc_id="docSecret", base_url="https://h/api")
    assert "docSecret" not in caplog.text


@pytest.mark.parametrize("balise", [
    '<script src="https://grist.numerique.gouv.fr:x@evil.example/a.js"></script>',      # identifiants : hôte réel ailleurs
    '<script src="https://grist.numerique.gouv.fr@evil.example/a.js"></script>',
    '<script src="//evil.example/a.js"></script>',                                     # protocole relatif
    '<script src=https://evil.example/a.js></script>',                                 # sans guillemets
    '<script src="https://evil.example/a.js" data-integrity="sha384-abc" data-crossorigin></script>',  # faux attributs
    '<img srcset="https://evil.example/a.png 2x">',
])
def test_hotes_contournements_refuses(tmp_path, balise):
    (tmp_path / "w.html").write_text(balise + "\n")
    assert hotes.ecarts(tmp_path, ["w.html"]), balise


def test_hote_reel():
    assert hotes.hote("https://GRIST.numerique.gouv.fr:443/x") == "grist.numerique.gouv.fr"
    assert hotes.hote("https://grist.numerique.gouv.fr:x@evil.example/") == ""
    assert hotes.hote("//cdn.example/x") == "cdn.example"
