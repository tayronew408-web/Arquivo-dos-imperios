import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "ferramentas"))
from verificar import verificar  # noqa: E402

EP = "ep001-kodak"


class Verificador(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.raiz = Path(t.name) / "projeto"
        shutil.copytree(RAIZ, self.raiz, ignore=shutil.ignore_patterns(
            ".git", "*.mp3", "*.mp4", "*.wav", "*.jpg", "*.png"))
        licencas = self.raiz / "assets" / EP / "licencas.csv"
        self.cabecalho = licencas.read_text(encoding="utf-8").splitlines()[0]
        licencas.write_text(self.cabecalho + "\n", encoding="utf-8")

    def test_projeto_valido(self):
        self.assertEqual(verificar(self.raiz), [])

    def test_imagem_sem_licenca_e_recusada(self):
        (self.raiz / "assets" / EP / "foto.jpg").write_bytes(b"x")
        self.assertTrue(any("foto.jpg" in e for e in verificar(self.raiz)))

    def test_imagem_com_licenca_e_aceita(self):
        (self.raiz / "assets" / EP / "foto.jpg").write_bytes(b"x")
        (self.raiz / "assets" / EP / "licencas.csv").write_text(
            self.cabecalho + "\nfoto.jpg,T,A,Arquivo,https://exemplo.org,Domínio público,,2026-12-24\n",
            encoding="utf-8")
        self.assertEqual(verificar(self.raiz), [])

    def test_publicacao_automatica_e_recusada(self):
        p = self.raiz / "config/producao.json"
        d = json.loads(p.read_text(encoding="utf-8"))
        d["publicacao_automatica"] = True
        p.write_text(json.dumps(d), encoding="utf-8")
        self.assertTrue(any("publicacao_automatica" in e for e in verificar(self.raiz)))

    def test_cor_invalida_e_recusada(self):
        p = self.raiz / "config/marca.json"
        p.write_text(p.read_text(encoding="utf-8").replace("#C6A15B", "dourado"), encoding="utf-8")
        self.assertTrue(any("cor inválida" in e for e in verificar(self.raiz)))


class Etapa1(unittest.TestCase):
    """Roda o script numa pasta pessoal temporária, com edge-tts simulado (sem rede)."""

    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.casa = Path(t.name)
        falso = self.casa / "bin" / "edge-tts"
        falso.parent.mkdir()
        falso.write_text('#!/usr/bin/env bash\nwhile [ $# -gt 0 ]; do\n'
                         '[ "$1" = --write-media ] && echo audio > "$2"\nshift\ndone\n')
        falso.chmod(0o755)
        self.env = {**os.environ, "HOME": str(self.casa),
                    "PATH": f"{falso.parent}{os.pathsep}{os.environ['PATH']}"}

    def rodar(self, script):
        return subprocess.run(["bash", str(script)], env=self.env, capture_output=True,
                              text=True, timeout=600).stdout

    def test_avulso_cria_estrutura_e_preserva_o_que_existe(self):
        script = self.casa / "Download" / "etapa1.sh"
        script.parent.mkdir()
        shutil.copy(RAIZ / "ferramentas/etapa1.sh", script)
        outro = self.casa / "NEXORBIN/labs/a.txt"
        outro.parent.mkdir(parents=True)
        outro.write_text("intocado")
        self.rodar(script)
        projeto = self.casa / "NEXORBIN/arquivo-dos-imperios"
        self.assertEqual(verificar(projeto), [])
        for nome in ("config/marca.json", "config/producao.json"):
            self.assertEqual((projeto / nome).read_text(), (RAIZ / nome).read_text())
        (projeto / "README.md").write_text("editado")
        self.rodar(script)
        self.assertEqual((projeto / "README.md").read_text(), "editado")
        self.assertEqual(outro.read_text(), "intocado")

    def test_no_repositorio_usa_a_propria_pasta(self):
        repo = self.casa / "clone"
        shutil.copytree(RAIZ, repo, ignore=shutil.ignore_patterns(".git"))
        saida = self.rodar(repo / "ferramentas/etapa1.sh")
        self.assertIn(f"Projeto: {repo.resolve()}", saida)
        self.assertFalse((self.casa / "NEXORBIN").exists())


if __name__ == "__main__":
    unittest.main()
