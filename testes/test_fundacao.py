"""Testes da fundação. Não usam internet nem serviços pagos: FFmpeg, Edge-TTS e
Node são simulados, e tudo acontece em pastas temporárias."""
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
import verificar as v  # noqa: E402

EP = "ep001-kodak"
FOTO = "foto.jpg,T,A,Biblioteca do Congresso,https://exemplo.org/1,Domínio público,,2026-12-24"
FONTE = "f1,Fundada em 1892,Livro X,https://exemplo.org/a,2026-12-24,,confirmada"


class Base(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.temp = Path(t.name).resolve()


class Verificador(Base):
    def setUp(self):
        super().setUp()
        self.raiz = self.temp / "projeto"
        for p in v.COMUNS:
            (self.raiz / p).mkdir(parents=True)
        for p in v.POR_EPISODIO:
            (self.raiz / p / EP).mkdir(parents=True)
        for nome in ("marca.json", "producao.json"):
            shutil.copy(RAIZ / "config" / nome, self.raiz / "config" / nome)
        self.pasta = self.raiz / "assets" / EP
        self.licencas()
        self.fontes()

    def licencas(self, *linhas):
        (self.pasta / "licencas.csv").write_text(
            "\n".join([",".join(v.LICENCAS), *linhas]) + "\n", encoding="utf-8")

    def fontes(self, *linhas):
        (self.raiz / "research" / EP / "fontes.csv").write_text(
            "\n".join([",".join(v.FONTES), *linhas]) + "\n", encoding="utf-8")

    def foto(self, nome="foto.jpg"):
        (self.pasta / nome).write_bytes(b"x")

    def acusa(self, *trechos):
        """Exige exatamente um erro, com todos os trechos."""
        erros = v.verificar(self.raiz)
        self.assertEqual(len(erros), 1, erros)
        for t in trechos:
            self.assertIn(t, erros[0])

    def test_projeto_valido_sem_fontes_nem_roteiro(self):
        self.assertEqual(v.verificar(self.raiz), [])

    def test_repositorio_atual_e_valido(self):
        self.assertEqual(v.verificar(RAIZ, midia=False), [])

    # episódios
    def test_projeto_sem_episodios(self):
        for p in v.POR_EPISODIO:
            shutil.rmtree(self.raiz / p / EP)
        self.acusa("nenhum episódio encontrado")

    def test_episodio_sem_pasta_obrigatoria(self):
        for p in v.POR_EPISODIO:
            with self.subTest(pasta=p):
                guardada = self.temp / "guardada"
                (self.raiz / p / EP).rename(guardada)
                self.assertIn(f"pasta ausente: {p}/{EP}/", v.verificar(self.raiz))
                guardada.rename(self.raiz / p / EP)

    def test_csv_ausente(self):
        (self.raiz / "research" / EP / "fontes.csv").unlink()
        self.acusa("arquivo ausente", f"research/{EP}/fontes.csv")
        self.fontes()
        (self.pasta / "licencas.csv").unlink()
        self.acusa("arquivo ausente", f"assets/{EP}/licencas.csv")

    # licenças
    def test_midia_com_licenca_e_aceita(self):
        self.foto()
        self.licencas(FOTO)
        self.assertEqual(v.verificar(self.raiz), [])

    def test_midia_sem_licenca(self):
        self.foto()
        self.acusa("sem licença registrada", "foto.jpg")

    def test_licenca_de_arquivo_inexistente(self):
        self.licencas(FOTO)
        self.acusa("linha 2", "não existe", "foto.jpg")
        self.assertEqual(v.verificar(self.raiz, midia=False), [])

    def test_licenca_duplicada(self):
        self.foto()
        self.licencas(FOTO, "./" + FOTO)
        self.acusa("linha 3", "repetido", "linha 2")

    def test_licenca_fora_da_pasta_do_episodio(self):
        self.licencas(FOTO.replace("foto.jpg", "../foto.jpg"))
        self.acusa("deve ficar dentro")

    def test_campos_da_licenca(self):
        self.foto()
        for de, para, esperado in [
                ("Biblioteca do Congresso", "", "falta origem"),
                ("Biblioteca do Congresso", "Google Imagens", "origem não identificável"),
                ("Domínio público", "", "falta licenca"),
                ("Domínio público", "Desconhecida", "licenca não identificável"),
                ("https://exemplo.org/1", "", "falta link"),
                ("https://exemplo.org/1", "exemplo", "link inválido"),
                ("2026-12-24", "", "falta data_consulta"),
                ("2026-12-24", "24/12/2026", "AAAA-MM-DD"),
                ("2026-12-24", "2026-02-30", "AAAA-MM-DD")]:
            with self.subTest(esperado=esperado, valor=para):
                self.licencas(FOTO.replace(de, para))
                self.acusa("linha 2", esperado)

    # fontes
    def test_fonte_valida(self):
        self.fontes(FONTE)
        self.assertEqual(v.verificar(self.raiz), [])

    def test_fonte_com_id_duplicado(self):
        self.fontes(FONTE, FONTE)
        self.acusa("linha 3", "id repetido: f1", "linha 2")

    def test_campos_da_fonte(self):
        for de, para, esperado in [
                ("f1", "", "falta id"), ("Livro X", "", "falta fonte"),
                ("Fundada em 1892", "", "falta afirmacao"),
                ("https://exemplo.org/a", "ftp://exemplo.org", "link inválido"),
                ("2026-12-24", "ontem", "AAAA-MM-DD")]:
            with self.subTest(esperado=esperado):
                self.fontes(FONTE.replace(de, para))
                self.acusa("linha 2", esperado)

    def test_roteiro_exige_fontes(self):
        (self.raiz / "scripts" / EP / "roteiro.md").write_text("texto")
        self.acusa("já tem roteiro")
        self.fontes(FONTE)
        self.assertEqual(v.verificar(self.raiz), [])

    def test_virgula_sem_aspas_e_acusada(self):
        self.fontes(FONTE + ",sobrou")
        self.acusa("colunas demais")

    # configuração
    def test_publicacao_automatica_e_recusada(self):
        p = self.raiz / "config/producao.json"
        d = json.loads(p.read_text(encoding="utf-8"))
        d["publicacao_automatica"] = True
        p.write_text(json.dumps(d), encoding="utf-8")
        self.acusa("publicacao_automatica")

    def test_cor_invalida_e_recusada(self):
        p = self.raiz / "config/marca.json"
        p.write_text(p.read_text(encoding="utf-8").replace("#C6A15B", "dourado"), encoding="utf-8")
        self.acusa("cor inválida")

    # arquivos grandes
    @unittest.skipUnless(shutil.which("git"), "git não instalado")
    def test_arquivo_grande_nao_rastreado(self):
        subprocess.run(["git", "init", "-q", str(self.raiz)], check=True)
        (self.raiz / ".gitignore").write_text("*.mp4\n")
        for nome in ("dados é.bin", "video.mp4"):
            with (self.raiz / nome).open("wb") as f:
                f.truncate(v.LIMITE_MB * 1048576 + 1)
        erros, avisos = v.grandes_no_git(self.raiz)
        self.assertEqual(avisos, [])
        self.assertEqual(len(erros), 1, erros)  # o .mp4 está no .gitignore
        self.assertIn("dados é.bin", erros[0])
        subprocess.run(["git", "-C", str(self.raiz), "add", "dados é.bin"], check=True)
        self.assertEqual(v.grandes_no_git(self.raiz)[0], erros)


FFMPEG = r'''
case "$*" in
  *-version*) echo "ffmpeg version simulado Copyright"
    [ "${FALHA:-}" = abrir ] && { echo "CANNOT LINK EXECUTABLE" >&2; exit 1; }; exit 0 ;;
  *-encoders*) [ "${FALHA:-}" = codificador ] || echo " V....D libx264 H.264"
    echo " A....D aac AAC"; echo " A....D outro (codec libx264)"; exit 0 ;;
  *-filters*) for f in zoompan xfade subtitles loudnorm sidechaincompress; do echo " ... $f V->V x"; done
    [ "${FALHA:-}" = filtro ] || echo " ... drawtext V->V x"; exit 0 ;;
esac
case "$*" in *1280x720*) t=720 ;; *) t=1080 ;; esac
echo "$t" >> "$HOME/testes-feitos"
case "${FALHA:-}" in
  codificador) echo "Unknown encoder 'libx264'" >&2; exit 8 ;;
  espaco) echo "av_interleaved_write_frame(): No space left on device" >&2; exit 1 ;;
  morto) exit 137 ;;
esac
for destino; do :; done
echo video > "$destino"
'''
EDGE = r'''
while [ $# -gt 0 ]; do
  [ "$1" = --write-media ] && echo audio > "$2"
  shift
done
'''


class Etapa1(Base):
    """Roda o script numa pasta pessoal temporária, com programas simulados."""

    def setUp(self):
        super().setUp()
        self.bin = self.temp / "bin"
        self.bin.mkdir()
        for nome, corpo in {"ffmpeg": FFMPEG, "ffprobe": "echo ffprobe version simulado",
                            "node": "echo v0", "edge-tts": EDGE}.items():
            self.simular(nome, corpo)
        self.outro = self.temp / "NEXORBIN/labs"
        (self.outro / "sub").mkdir(parents=True)
        (self.outro / "a.txt").write_text("intocado")
        (self.outro / "sub/b.sh").write_text("echo b")
        self.projeto = self.temp / "NEXORBIN/arquivo-dos-imperios"
        self.script = self.temp / "Download/etapa1.sh"
        self.script.parent.mkdir()
        shutil.copy(RAIZ / "ferramentas/etapa1.sh", self.script)

    def simular(self, nome, corpo):
        # caminho real do bash: o Android não tem /usr/bin/env
        (self.bin / nome).write_text(f"#!{shutil.which('bash')}\n{corpo}\n")
        (self.bin / nome).chmod(0o755)

    def rodar(self, *opcoes, falha="", script=None):
        env = {**os.environ, "HOME": str(self.temp), "FALHA": falha,
               "PATH": f"{self.bin}{os.pathsep}{os.environ['PATH']}"}
        r = subprocess.run(["bash", str(script or self.script), *opcoes], env=env,
                           capture_output=True, text=True, timeout=120)
        return r.returncode, r.stdout + r.stderr

    def feitos(self):
        p = self.temp / "testes-feitos"
        return p.read_text().split() if p.exists() else []

    @staticmethod
    def retrato(pasta):
        return {str(a.relative_to(pasta)): (a.stat().st_mtime_ns, a.read_bytes() if a.is_file() else b"")
                for a in [pasta, *pasta.rglob("*")]}

    def test_cria_estrutura_valida(self):
        codigo, saida = self.rodar()
        self.assertEqual(codigo, 0, saida)
        self.assertEqual(v.verificar(self.projeto), [])
        self.assertEqual(self.feitos(), ["1080"])
        for nome in ("config/marca.json", "config/producao.json"):
            self.assertEqual((self.projeto / nome).read_text(), (RAIZ / nome).read_text())
        self.assertEqual(list((self.projeto / "logs").glob("teste-*")), [])

    def test_preserva_arquivos_existentes(self):
        self.rodar()
        for a in self.projeto.rglob("*"):
            if a.is_file():
                a.write_text("editado pelo dono")
        antes = self.retrato(self.projeto)
        self.rodar("--com-720p")
        depois = self.retrato(self.projeto)
        for nome, conteudo in antes.items():
            if (self.projeto / nome).is_file():
                self.assertEqual(depois[nome], conteudo, nome)

    def test_nao_modifica_outros_projetos(self):
        antes = self.retrato(self.outro)
        self.rodar("--com-720p")
        self.rodar(falha="espaco")
        self.assertEqual(self.retrato(self.outro), antes)
        self.assertEqual({p.name for p in self.outro.parent.iterdir()}, {"labs", "arquivo-dos-imperios"})

    def test_no_repositorio_usa_a_propria_pasta(self):
        repo = self.temp / "clone"
        for p in ("config", "ferramentas"):
            shutil.copytree(RAIZ / p, repo / p)
        shutil.copy(RAIZ / "AGENTS.md", repo)
        _, saida = self.rodar(script=repo / "ferramentas/etapa1.sh")
        self.assertIn(f"Projeto: {repo}", saida)
        self.assertFalse(self.projeto.exists())

    def test_720p_vem_antes_do_1080p(self):
        codigo, saida = self.rodar("--com-720p")
        self.assertEqual(codigo, 0, saida)
        self.assertEqual(self.feitos(), ["720", "1080"])

    def test_falha_em_720p_pula_1080p(self):
        codigo, saida = self.rodar("--com-720p", falha="morto")
        self.assertEqual(codigo, 1)
        self.assertEqual(self.feitos(), ["720"])
        self.assertIn("teste 1080p pulado", saida)

    def test_diagnostico_de_falha_do_ffmpeg(self):
        for falha, esperados in {
                "codificador": ["codificador libx264 ausente", "Ausentes no FFmpeg: libx264",
                                "nao tem o codificador", "Unknown encoder"],
                "espaco": ["acabou o espaco", "No space left on device"],
                "morto": ["codigo 137", "o sistema encerrou o FFmpeg"],
                "abrir": ["ffmpeg esta instalado, mas nao abre", "Testes pulados"]}.items():
            with self.subTest(falha=falha):
                codigo, saida = self.rodar(falha=falha)
                self.assertEqual(codigo, 1)
                for e in esperados:
                    self.assertIn(e, saida)
        logs = "".join(a.read_text() for a in (self.projeto / "logs").glob("etapa1-*.log"))
        self.assertIn("No space left on device", logs)

    def test_filtro_ausente_vira_aviso(self):
        codigo, saida = self.rodar(falha="filtro")
        self.assertEqual(codigo, 0, saida)
        self.assertIn("[AVISO] filtro drawtext ausente (textos na tela)", saida)

    def test_opcao_desconhecida_nao_cria_nada(self):
        codigo, saida = self.rodar("--1080")
        self.assertEqual(codigo, 2)
        self.assertIn("opcao desconhecida", saida)
        self.assertFalse(self.projeto.exists())


if __name__ == "__main__":
    unittest.main()
