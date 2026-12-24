"""Testes da narração e das legendas, com voz e FFmpeg simulados. Sem internet."""
import contextlib
import io
import json
import random
import re
import shutil
import sys
import tempfile
import types
import unittest
import wave
from pathlib import Path
from unittest import mock

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "ferramentas"))
import narrar as n  # noqa: E402

EP = "ep001-kodak"
ROTEIRO = """# Título
> nota
## Um
Primeira frase do capítulo. Outra frase, com vírgula.
<!-- cena: x -->
## Dois
Texto do segundo capítulo.
"""


def tempos(texto, passo=0.4):
    """Imita o Edge-TTS: palavras sem pontuação, com início e fim."""
    return [[round(i * passo, 3), round(i * passo + 0.3, 3), p]
            for i, p in enumerate(re.findall(r"\w+", texto))]


class VozFalsa:
    pedidos = []
    falhar_em = None

    def __init__(self, texto, voz, *, rate, pitch, boundary="SentenceBoundary"):
        self.texto, self.boundary = texto, boundary
        VozFalsa.pedidos.append(texto)

    async def stream(self):
        if VozFalsa.falhar_em and VozFalsa.falhar_em in self.texto:
            raise ConnectionError("sem rede")
        marcas = tempos(self.texto)
        yield {"type": "audio", "data": b"\1\0" * round(marcas[-1][1] * n.TAXA)}
        for i, f, p in marcas:
            yield {"type": self.boundary, "offset": i * 1e7, "duration": (f - i) * 1e7, "text": p}


class Roteiro(unittest.TestCase):
    def ler(self, texto):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "r.md"
            p.write_text(texto, encoding="utf-8")
            return n.ler_roteiro(p)

    def test_capitulos_sem_notas(self):
        self.assertEqual(self.ler(ROTEIRO), [
            ("Um", "Primeira frase do capítulo. Outra frase, com vírgula."),
            ("Dois", "Texto do segundo capítulo.")])

    def test_erros_explicados(self):
        for texto, trecho in {"solto\n## A\nb": "antes do primeiro", "# só título": "não tem capítulos",
                              "## A\n> nota": "sem texto", "## A\n### B\nc": "use só"}.items():
            with self.subTest(trecho=trecho), self.assertRaisesRegex(n.Erro, trecho):
                self.ler(texto)


class Legendas(unittest.TestCase):
    def conferir(self, texto, palavras=None):
        b = n.blocos(texto, palavras or tempos(texto))
        self.assertEqual(" ".join(t for _, _, t in b), texto)  # nada se perde nem se repete
        for (i, f, _), (i2, _, _) in zip(b, b[1:]):
            self.assertLessEqual(i, f)
            self.assertLess(i, i2)
        return b

    def test_pontuacao_volta_e_frases_separam(self):
        b = self.conferir('Em 1888, nasceu a câmera. "Você aperta o botão", dizia o anúncio (o primeiro). Fim!')
        self.assertEqual(b[0][2], "Em 1888, nasceu a câmera.")
        self.assertTrue(b[1][2].startswith('"Você'))

    def test_frase_longa_sem_pontuacao_respeita_o_tamanho(self):
        for i, f, t in self.conferir(" ".join(["palavra"] * 60) + "."):
            self.assertLessEqual(len(t), n.BLOCO)
            self.assertLessEqual(f - i, n.DURACAO_MAX)

    def test_textos_variados(self):
        r = random.Random(7)
        vocab = ["a", "Kodak", "guarda-chuva", "1.500", "é", "d'água", "fotografia", "(sim)", '"não"',
                 "fim.", "então,", "S.A.", "— talvez", "US$ 10", "R$ 3,5", "50%"]
        for _ in range(400):
            texto = " ".join(r.choice(vocab) for _ in range(r.randint(1, 60)))
            if re.search(r"\w", texto):
                with self.subTest(texto=texto):
                    self.conferir(texto)

    def test_palavra_que_a_voz_mudou_nao_quebra(self):
        texto = "Custava R$ 25 na época. Era caro."
        marcas = tempos(texto)
        marcas[1][2] = "reais"  # não existe no texto
        self.conferir(texto, marcas)

    def test_srt(self):
        srt = n.montar_srt([(0, 1, "Oi."), (1.1, 3661.5, "Uma legenda comprida o bastante para virar duas linhas.")])
        self.assertIn("1\n00:00:00,000 --> 00:00:01,100\nOi.\n\n2\n00:00:01,100 --> 01:01:01,800\n", srt)
        self.assertTrue(all(len(linha) <= n.LINHA for linha in srt.splitlines()))


class Comando(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.raiz = Path(t.name)
        shutil.copytree(RAIZ / "config", self.raiz / "config")
        p = self.raiz / "config/producao.json"  # estes testes simulam o Edge-TTS
        d = json.loads(p.read_text(encoding="utf-8"))
        d["voz"] = {"motor": "edge-tts", "nome": "v", "rate": "-8%", "pitch": "-6Hz"}
        p.write_text(json.dumps(d), encoding="utf-8")
        (self.raiz / "docs").mkdir()
        shutil.copy(RAIZ / "docs/roteiro-exemplo.md", self.raiz / "docs")
        self.roteiro = self.raiz / "scripts" / EP / "roteiro.md"
        self.roteiro.parent.mkdir(parents=True)
        self.roteiro.write_text(ROTEIRO, encoding="utf-8")
        self.pasta = self.raiz / "narration" / EP
        VozFalsa.pedidos, VozFalsa.falhar_em = [], None
        for p in (mock.patch.object(n, "RAIZ", self.raiz),
                  mock.patch.object(n, "decodificar", lambda mp3: mp3.read_bytes()),
                  mock.patch.dict(sys.modules, edge_tts=types.SimpleNamespace(Communicate=VozFalsa))):
            p.start()
            self.addCleanup(p.stop)

    def rodar(self, *args):
        """Devolve (saída, textos pedidos à voz)."""
        VozFalsa.pedidos = []
        with contextlib.redirect_stdout(io.StringIO()) as s:
            self.assertEqual(n.main(list(args)), 0)
        return s.getvalue(), VozFalsa.pedidos

    def test_gera_tudo_com_tempos_coerentes(self):
        self.assertEqual(len(self.rodar(EP)[1]), 2)
        linha = json.loads((self.pasta / "linha-do-tempo.json").read_text(encoding="utf-8"))
        c1, c2 = linha["capitulos"]
        self.assertAlmostEqual(c2["inicio"], c1["fim"] + n.PAUSA, places=2)
        with wave.open(str(self.pasta / "narracao.wav")) as w:
            self.assertAlmostEqual(w.getnframes() / w.getframerate(), linha["duracao"], places=2)
        srt = (self.raiz / "subtitles" / EP / f"{EP}.srt").read_text(encoding="utf-8")
        s = c2["inicio"]
        self.assertIn(f"00:00:{int(s):02},{round(s % 1 * 1000):03} --> ", srt)
        self.assertIn("Texto do segundo capítulo.", srt)

    def test_so_refaz_o_que_mudou_e_guarda_a_versao_antiga(self):
        self.rodar(EP)
        self.assertEqual(self.rodar(EP)[1], [])
        antigos = set(self.pasta.glob("*.mp3"))
        self.roteiro.write_text(ROTEIRO.replace("segundo", "novo"), encoding="utf-8")
        self.assertEqual(self.rodar(EP)[1], ["Texto do novo capítulo."])
        self.assertTrue(antigos < set(self.pasta.glob("*.mp3")))

    def test_trocar_a_ordem_nao_refaz(self):
        self.rodar(EP)
        cabeca, um, dois = ROTEIRO.split("## ")
        self.roteiro.write_text(f"{cabeca}## {dois}\n## {um}", encoding="utf-8")
        self.assertEqual(self.rodar(EP)[1], [])

    def test_refazer_um_capitulo(self):
        self.rodar(EP)
        self.assertEqual(self.rodar(EP, "--refazer", "2")[1], ["Texto do segundo capítulo."])
        with self.assertRaisesRegex(n.Erro, "capítulo 9 não existe"):
            self.rodar(EP, "--refazer", "9")

    def test_queda_da_internet_mantem_os_prontos(self):
        VozFalsa.falhar_em = "segundo"
        with self.assertRaisesRegex(n.Erro, "sem rede"):
            self.rodar(EP)
        VozFalsa.falhar_em = None
        self.assertEqual(self.rodar(EP)[1], ["Texto do segundo capítulo."])

    def test_conferir_nao_gera_nada(self):
        saida, pedidos = self.rodar(EP, "--conferir")
        self.assertEqual(pedidos, [])
        self.assertIn("pendente", saida)
        self.assertIn("a meta é de 1500 a 2200", saida)
        self.assertFalse(self.pasta.exists())

    def test_roteiro_de_exemplo(self):
        self.rodar("--teste")
        self.assertTrue((self.raiz / "previews/teste-voz/teste-voz.srt").is_file())

    def test_episodio_invalido_ou_sem_roteiro(self):
        with self.assertRaisesRegex(n.Erro, "fora do padrão"):
            self.rodar("../fora")
        with self.assertRaisesRegex(n.Erro, "roteiro não encontrado"):
            self.rodar("ep002-outro")


class Piper(unittest.TestCase):
    VOZ = {"motor": "piper", "nome": "v", "modelo": "x.onnx", "ritmo": 1.1, "pausa_frase": 0.45}

    def test_tempo_de_cada_palavra(self):
        fonemas = [("^", 0.2), ("a", 0.1), ("b", 0.1), (" ", 0.05), ("c", 0.3), (".", 0.2)]
        self.assertEqual(n.tempos_das_palavras("Um, dois.", fonemas, 1.0),
                         [[1.2, 1.4, "Um"], [1.45, 1.75, "dois"]])

    def test_palavras_unidas_pela_voz_dividem_o_tempo(self):
        t = n.tempos_das_palavras("de um rolo", [("a", 1.0), (" ", 0), ("b", 1.0)], 0)
        self.assertEqual([p for _, _, p in t], ["de", "um", "rolo"])
        self.assertEqual((t[0][0], t[-1][1]), (0, 2.0))
        self.assertTrue(all(a[1] <= b[0] for a, b in zip(t, t[1:])))

    def test_frase_so_com_pontuacao(self):
        self.assertEqual(n.tempos_das_palavras("...", [(".", 0.2)], 0), [])

    def test_mudar_o_ritmo_muda_o_nome_do_audio(self):
        self.assertNotEqual(n.nome_do_capitulo("T", "x", self.VOZ),
                            n.nome_do_capitulo("T", "x", {**self.VOZ, "ritmo": 1.0}))

    def test_sem_piper_explica_o_que_fazer(self):
        with mock.patch.dict(sys.modules, {"piper_tts": None}), self.assertRaises(n.Erro) as c:
            n.gerar_capitulo(Path("."), "x", "Texto.", self.VOZ)
        self.assertIn("Nada foi instalado", str(c.exception))


if __name__ == "__main__":
    unittest.main()
