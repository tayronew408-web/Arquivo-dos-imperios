"""Testes do download de imagens e da thumbnail. Sem internet e sem FFmpeg."""
import contextlib
import io
import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "ferramentas"))
import baixar_imagens as b  # noqa: E402
import capa  # noqa: E402

EP = "ep001-kodak"
JPG = b"\xff\xd8\xff" + b"x" * 50
CABECALHO = "arquivo,titulo,autor,origem,link,licenca,credito_exigido,data_consulta\n"


def item(*arquivos):
    return {"resources": [{"files": [list(arquivos)]}]}


class Base(unittest.TestCase):
    def setUp(self):
        self.raiz = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.raiz)
        self.pasta = self.raiz / "assets" / EP
        self.pasta.mkdir(parents=True)

    def registrar(self, *pares):
        (self.pasta / "licencas.csv").write_text(
            CABECALHO + "".join(f"{a},t,a,o,{l},CC0,n,2026-12-24\n" for a, l in pares), encoding="utf-8")


class Baixar(Base):
    def rodar(self, resposta):
        saida = io.StringIO()
        with mock.patch.object(b, "RAIZ", self.raiz), mock.patch.object(b, "pedir", resposta), \
                mock.patch.object(b.time, "sleep"), contextlib.redirect_stdout(saida):
            return b.main([EP]), saida.getvalue()

    def test_baixa_e_preserva_o_que_existe(self):
        self.registrar(("a.jpg", b.COMMONS + "A.jpg"), ("b.jpg", b.COMMONS + "B.jpg"))
        (self.pasta / "a.jpg").write_bytes(b"minha")
        self.assertEqual(self.rodar(lambda url: JPG)[0], 0)
        self.assertEqual((self.pasta / "a.jpg").read_bytes(), b"minha")
        self.assertEqual((self.pasta / "b.jpg").read_bytes(), JPG)

    def test_para_de_insistir_quando_o_site_recusa(self):
        self.registrar(("a.jpg", b.COMMONS + "A.jpg"), ("b.jpg", b.COMMONS + "B.jpg"))
        pedir = mock.Mock(side_effect=b.Recusado("código 429"))
        codigo, saida = self.rodar(pedir)
        self.assertEqual((codigo, pedir.call_count), (1, 1))
        self.assertIn("Faltam 2", saida)
        self.assertIn(b.COMMONS + "B.jpg", saida)

    def test_pagina_de_erro_nao_vira_imagem(self):
        self.registrar(("a.jpg", b.COMMONS + "A.jpg"))
        self.assertEqual(self.rodar(lambda url: b"<html>")[0], 1)
        self.assertEqual([p.name for p in self.pasta.iterdir()], ["licencas.csv"])

    def test_nome_nao_sai_da_pasta(self):
        self.registrar(("../fora.jpg", b.COMMONS + "A.jpg"))
        self.assertEqual(self.rodar(lambda url: JPG)[0], 1)
        self.assertFalse((self.pasta.parent / "fora.jpg").exists())

    def test_original_pesado_da_lugar_ao_jpg(self):
        jpg = [{"mimetype": "image/jpeg", "width": w, "url": f"j{w}"} for w in (640, 1024)]
        tiff = {"mimetype": "image/tiff", "url": "t", "size": 1000}
        self.assertEqual(b.escolher(item(*jpg, tiff)), "t")
        self.assertEqual(b.escolher(item(*jpg, {**tiff, "size": b.LIMITE_TIFF + 1})), "j1024")
        with self.assertRaises(ValueError):
            b.escolher(item())


class Capa(Base):
    def preparar(self, **mudar):
        shutil.copytree(RAIZ / "config", self.raiz / "config")
        pasta = self.raiz / "thumbnails" / EP
        pasta.mkdir(parents=True)
        (pasta / "capa.json").write_text(json.dumps(
            {"imagem": "a.jpg", "largura": 1024, "x": 400, "y": 0, "linhas": ["UM", "DOIS"], **mudar}))
        self.registrar(("a.jpg", b.COMMONS + "A.jpg"))

    def erro(self):
        with self.assertRaises(capa.Erro) as c:
            capa.criar(self.raiz, EP)
        return str(c.exception)

    def test_recusa_imagem_sem_licenca(self):
        self.preparar(imagem="outra.jpg")
        self.assertIn("licencas.csv", self.erro())

    def test_avisa_que_falta_baixar(self):
        self.preparar()
        self.assertIn("baixar_imagens.py", self.erro())

    def test_recusa_texto_longo(self):
        self.preparar(linhas=["UM TEXTO COMPRIDO DEMAIS PARA A CAPA"])
        self.assertIn("30 letras", self.erro())


if __name__ == "__main__":
    unittest.main()
