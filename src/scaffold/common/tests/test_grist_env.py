"""Le script du projet délègue à grist_kit.environnement (testé dans le kit). Aucun réseau."""
import subprocess

from grist_kit import environnement
from scripts import grist_env


def test_le_script_delegue_au_kit():
    assert grist_env.main is environnement.main


def test_refus_hors_next_et_main(tmp_path, capsys):
    subprocess.run(["git", "init", "-q", "-b", "feature/x", str(tmp_path)], check=True)
    (tmp_path / ".env").write_text("GRIST_DOC_ID_PREPROD=secretpre\n")
    assert grist_env.main(["auto"], racine=tmp_path, environ={}, trousseau=lambda: "") == 1
    assert "secret" not in "".join(capsys.readouterr())
