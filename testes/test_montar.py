"""Testes da montagem. Sem internet: a voz é um tom gerado aqui. Os testes de vídeo
usam o FFmpeg real, em tamanho mínimo, e são pulados se ele não existir."""
import contextlib
import io
import json
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
import wave
from pathlib import Path
from unittest import mock

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "ferramentas"))
import montar as m  # noqa: E402
import narrar as n  # noqa: E402
from verificar import LICENCAS, verificar_licencas  # noqa: E402

EP = "ep001-kodak"
ROTEIRO = """# Título
## Um
<!-- imagem: larga.png | esquerda -->
Primeira frase do capítulo aqui. <!-- imagem: retrato.png | parado --> Outra frase, um pouco maior, com vírgula.
<!-- nota solta: não vira cena -->
## Dois
Texto do segundo capítulo. <!-- cartao: 1888 | A primeira câmera: "50%" d'água, \\ e [tudo] --> Mais um pouco de texto para narrar.
"""
REGISTRO = "{},T,A,Acervo próprio,https://exemplo.org/1,Obra própria,,2026-12-24"


def tem_ffmpeg():
    try:
        m.achar_fonte()
    except m.Erro:
        return False
    return bool(shutil.which("ffmpeg") and shutil.which("ffprobe"))


class Cenas(unittest.TestCase):
    def test_interpretar(self):
        self.assertIsNone(m.interpretar("cena: ideia solta"))
        c = m.interpretar("Imagem: a b.jpg | Afastar | inteira")
        self.assertEqual((c["arquivo"], c["movimento"], c["inteira"]), ("a b.jpg", "afastar", True))
        self.assertEqual(m.interpretar("cartão: 1888")["titulo"], "1888")
        for ruim in ("imagem: a.jpg | girar", "imagem: ", "cartao: a | b | c"):
            with self.subTest(ruim), self.assertRaises(m.Erro):
                m.interpretar(ruim)

    def test_cenas_nao_mudam_o_texto_narrado(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "r.md"
            p.write_text(ROTEIRO, encoding="utf-8")
            com = n.ler_roteiro(p)
            cenas = m.ler_cenas(p, com)
            p.write_text(re.sub(r"<!--.*?-->", "", ROTEIRO), encoding="utf-8")
            self.assertEqual(n.ler_roteiro(p), com)
            self.assertEqual([pos for pos, _ in cenas[0]], [0, com[0][1].index("Outra")])
            self.assertEqual([pos for pos, _ in cenas[1]], [com[1][1].index("Mais")])
            p.write_text("## A\nmeia<!-- imagem: a.jpg -->noite", encoding="utf-8")
            with self.assertRaisesRegex(m.Erro, "meio de uma palavra"):
                m.ler_cenas(p, n.ler_roteiro(p))

    def test_quadros_somam_o_total(self):
        cenas = [{"inicio": i * 1.2345, "capitulo": "x", "titulo": "t"} for i in range(50)]
        m.em_quadros(cenas, 70, 30)
        self.assertEqual(sum(c["quadros"] for c in cenas), 70 * 30)
        with self.assertRaisesRegex(m.Erro, "curta demais"):
            m.em_quadros([{"inicio": t, "capitulo": "x", "titulo": "t"} for t in (0, 5, 5.2)], 9, 30)

    def test_dividir_sem_palavra_solta(self):
        self.assertEqual(m.dividir("Inscreva-se para conhecer as próximas histórias.", 44),
                         ["Inscreva-se para conhecer", "as próximas histórias."])
        self.assertEqual(m.dividir("", 44), [])


class Episodio(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.raiz = Path(t.name)
        shutil.copytree(RAIZ / "config", self.raiz / "config")
        p = self.raiz / "config/producao.json"
        self.config = json.loads(p.read_text(encoding="utf-8"))
        self.config["video"] = {"largura": 320, "altura": 180, "fps": 10}
        p.write_text(json.dumps(self.config), encoding="utf-8")
        for pasta in ("scripts", "narration", "assets"):
            (self.raiz / pasta / EP).mkdir(parents=True)
        (self.raiz / "music").mkdir()
        self.assets, self.voz = self.raiz / "assets" / EP, self.raiz / "narration" / EP
        self.roteiro = self.raiz / "scripts" / EP / "roteiro.md"
        self.roteiro.write_text(ROTEIRO, encoding="utf-8")
        self.registrar(self.assets, "larga.png", "retrato.png")
        for nome in ("larga.png", "retrato.png"):
            (self.assets / nome).write_bytes(b"x")
        self.narrar()
        for modulo in (m, n):
            p = mock.patch.object(modulo, "RAIZ", self.raiz)
            p.start()
            self.addCleanup(p.stop)

    def registrar(self, pasta, *nomes):
        (pasta / "licencas.csv").write_text(
            "\n".join([",".join(LICENCAS), *map(REGISTRO.format, nomes)]) + "\n", encoding="utf-8")

    def narrar(self):
        """Cria o que o narrar.py criaria: um tom contínuo e tempos de palavras."""
        capitulos = n.ler_roteiro(self.roteiro)
        nomes = [n.nome_do_capitulo(t, x, self.config["voz"]) for t, x in capitulos]
        tom = (b"\x00\x20" * 50 + b"\x00\xe0" * 50)
        for (_, texto), nome in zip(capitulos, nomes):
            marcas = [[i * .4, i * .4 + .3, p] for i, p in enumerate(re.findall(r"\w+", texto))]
            (self.voz / f"{nome}.json").write_text(json.dumps(marcas), encoding="utf-8")
            (self.voz / f"{nome}.mp3").write_bytes(tom * round(marcas[-1][1] * n.TAXA / 100))
        with mock.patch.object(n, "decodificar", lambda mp3: mp3.read_bytes()):
            n.montar(self.voz, self.voz / "x.srt", capitulos, nomes)

    def rodar(self, *args):
        with contextlib.redirect_stdout(io.StringIO()) as s:
            self.assertEqual(m.main([EP, *args]), 0)
        return s.getvalue()

    def recusa(self, trecho, *args):
        with self.assertRaisesRegex(m.Erro, trecho):
            self.rodar(*args)

    def test_conferir_nao_renderiza(self):
        saida = self.rodar("--conferir")
        self.assertIn("larga.png", saida)
        self.assertIn("cartão: Dois", saida)  # capítulo sem cena no começo ganha cartão
        self.assertNotIn("nota solta", saida)
        self.assertFalse((self.raiz / "renders").exists())

    def test_completo_exige_aprovacao(self):
        self.recusa("só sai depois da aprovação", "--completo")
        self.recusa("ainda não há prévia", "--aprovar")

    def test_material_sem_licenca_e_recusado(self):
        self.registrar(self.assets, "larga.png")
        self.recusa("sem licença registrada: retrato.png", "--conferir")

    def test_trilha_sem_licenca_e_recusada(self):
        t = self.raiz / "music/a.wav"
        t.write_bytes(b"x")
        self.recusa("arquivo ausente: music/licencas.csv", "--conferir", "--trilha", str(t))
        self.registrar(t.parent, "a.wav")
        self.rodar("--conferir", "--trilha", str(t))
        erros = []
        verificar_licencas(self.raiz, "music", erros)
        self.assertEqual(erros, [])

    def test_imagem_inexistente(self):
        self.roteiro.write_text(ROTEIRO.replace("larga.png", "outra.png"), encoding="utf-8")
        self.recusa("não existem: outra.png")

    def test_roteiro_mudou_depois_da_voz(self):
        self.roteiro.write_text(ROTEIRO.replace("Primeira", "Segunda"), encoding="utf-8")
        self.recusa("rode o narrar.py de novo")

    @unittest.skipUnless(tem_ffmpeg(), "sem FFmpeg ou sem fonte de letra")
    def test_imagem_provisoria_e_recusada(self):
        for nome, fonte in {"larga.png": "testsrc=s=400x225", "retrato.png": "color=c=gray:s=200x400"}.items():
            subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", fonte,
                            "-frames:v", "1", str(self.assets / nome)], check=True)
        self.recusa(r"imagem lisa.*: retrato\.png$")

    @unittest.skipUnless(tem_ffmpeg(), "sem FFmpeg ou sem fonte de letra")
    def test_da_previa_ao_video_completo(self):
        for nome, tam in {"larga.png": "400x225", "retrato.png": "200x400"}.items():
            subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", f"testsrc=s={tam}",
                            "-frames:v", "1", str(self.assets / nome)], check=True)
        trilha = self.raiz / "music/a.wav"
        with wave.open(str(trilha), "wb") as w:  # 3 s, mais curta que o vídeo: precisa repetir
            w.setnchannels(1), w.setsampwidth(2), w.setframerate(8000)
            w.writeframes((b"\x00\x10" * 20 + b"\x00\xf0" * 20) * 600)
        self.registrar(trilha.parent, "a.wav")
        previa = self.raiz / "previews" / EP / "previa.mp4"

        with mock.patch.object(m, "PREVIA", 9.0):
            self.rodar()
            self.assertAlmostEqual(self.medir(previa), 9.0, delta=0.15)
            self.recusa("só sai depois da aprovação", "--completo")
            self.rodar("--aprovar")
            saida = self.rodar("--completo", "--trilha", str(trilha))
        self.assertIn("reaproveitada", saida)  # aproveita o que a prévia já fez
        final = self.raiz / "renders" / EP / f"{EP}.mp4"
        linha = json.loads((self.voz / "linha-do-tempo.json").read_text(encoding="utf-8"))
        self.assertAlmostEqual(self.medir(final), m.ABERTURA + linha["duracao"] + m.ENCERRAMENTO, delta=0.15)
        self.assertEqual(self.pretos(final), [])

        # prévia feita com outra narração não pode ser aprovada
        registro = previa.with_suffix(".json")
        guardado = registro.read_text(encoding="utf-8")
        registro.write_text('{"narracao": ["antiga"]}', encoding="utf-8")
        self.recusa("versão antiga", "--aprovar")
        self.recusa("versão antiga", "--completo")
        registro.unlink()
        self.recusa("versão antiga", "--aprovar")
        registro.write_text(guardado, encoding="utf-8")

        # outra prévia derruba a aprovação antiga
        previa.write_bytes(previa.read_bytes() + b"x")
        self.recusa("mudou depois da aprovação", "--completo")

    @unittest.skipUnless(tem_ffmpeg(), "sem FFmpeg ou sem fonte de letra")
    def test_voz_comeca_no_tempo_certo(self):
        self.roteiro.write_text("## A\nUma frase bem curta.\n", encoding="utf-8")
        self.registrar(self.assets)
        for a in self.assets.glob("*.png"):
            a.unlink()
        self.narrar()
        self.rodar("--sem-legendas")
        r = subprocess.run(["ffmpeg", "-i", str(self.raiz / "previews" / EP / "previa.mp4"), "-af",
                            "silencedetect=n=-50dB:d=1", "-vn", "-f", "null", "-"],
                           capture_output=True, text=True).stderr
        self.assertAlmostEqual(float(re.search(r"silence_end: ([\d.]+)", r)[1]), m.ABERTURA, delta=0.1)

    @staticmethod
    def medir(video):
        r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of",
                            "csv=p=0", str(video)], capture_output=True, text=True, check=True)
        return float(r.stdout)

    @staticmethod
    def pretos(video):
        r = subprocess.run(["ffmpeg", "-i", str(video), "-vf", "blackdetect=d=1.2:pix_th=0.02", "-an",
                            "-f", "null", "-"], capture_output=True, text=True).stderr
        return re.findall(r"black_start.*", r)


class Sombra(unittest.TestCase):
    def test_desenho_proprio_fica_sem_sombra(self):
        cores = {"fundo": "#000000", "dourado": "#C6A15B", "branco": "#FFFFFF"}
        d = m.Desenho(1280, 720, 30, cores)
        cena = {"movimento": "parado", "inteira": False, "quadros": 10}
        self.assertIn("255*0'", d.imagem({**cena, "arquivo": "desenho-a.jpg"}, 16 / 9))
        self.assertNotIn("255*0'", d.imagem({**cena, "arquivo": "foto.jpg"}, 16 / 9))


if __name__ == "__main__":
    unittest.main()
