"""Testes dos Shorts. Sem internet e sem renderizar."""
import json
import sys
import tempfile
import unittest
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "ferramentas"))
import cortes as c  # noqa: E402
import narrar as n  # noqa: E402


class Trecho(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.pasta = Path(t.name)
        self.cap = [("A", "Um dois. Três quatro. Cinco seis.")]
        marcas = [[i, i + .5, p] for i, p in enumerate("Um dois Três quatro Cinco seis".split())]
        (self.pasta / "x.json").write_text(json.dumps(marcas), encoding="utf-8")
        self.linha = {"capitulos": [{"inicio": 10.0}]}

    def achar(self, a, z):
        return c.achar_trecho({"nome": "t", "comeca": a, "termina": z}, self.cap, ["x"], self.linha, self.pasta)

    def test_comeco_e_fim_seguem_a_voz(self):
        ini, fim = self.achar("Três", "quatro.")
        self.assertAlmostEqual(ini, 12 - c.FOLGA)
        self.assertAlmostEqual(fim, 13.85)

    def test_frase_inexistente_ou_invertida(self):
        for a, z in (("Sete", "seis."), ("Cinco", "dois.")):
            with self.assertRaises(n.Erro):
                self.achar(a, z)


class Recorte(unittest.TestCase):
    def test_tempo_relativo_e_sem_cena_curta(self):
        cenas = [{"inicio": x, "corte": False, "titulo": str(x)} for x in (0, 9.5, 14, 19.8)]
        novas, legendas = c.recortar(cenas, [(8, 11, "a"), (12, 13, "b"), (30, 31, "c")], 10, 20)
        self.assertEqual([x["titulo"] for x in novas], ["9.5", "14"])
        self.assertEqual([x["inicio"] for x in novas], [0.0, 4])
        self.assertEqual([x["corte"] for x in novas], [True, False])
        self.assertEqual(legendas, [(0, 1, "a"), (2, 3, "b")])


class EmPe(unittest.TestCase):
    def test_usa_a_versao_vertical_so_quando_existe(self):
        with tempfile.TemporaryDirectory() as t:
            (Path(t) / "desenho-a-vertical.jpg").touch()
            cenas = [{"tipo": "imagem", "arquivo": "desenho-a.jpg"}, {"tipo": "imagem", "arquivo": "b.jpg"},
                     {"tipo": "cartao", "titulo": "x"}]
            self.assertEqual([x.get("arquivo") for x in c.na_vertical(cenas, Path(t))],
                             ["desenho-a-vertical.jpg", "b.jpg", None])


class Episodios(unittest.TestCase):
    def test_frases_dos_cortes_existem_no_roteiro(self):
        arquivos = sorted((RAIZ / "scripts").glob("ep*/cortes.json"))
        self.assertTrue(arquivos)
        for arquivo in arquivos:
            textos = [t for _, t in n.ler_roteiro(arquivo.parent / "roteiro.md")]
            for corte in json.loads(arquivo.read_text(encoding="utf-8")):
                achados = [t for t in textos if corte["comeca"] in t and corte["termina"] in t]
                self.assertEqual(len(achados), 1, corte["nome"])


if __name__ == "__main__":
    unittest.main()
