#!/usr/bin/env python3
"""Cria os Shorts de um episódio: vídeos verticais com legenda grande e trilha.

  python3 ferramentas/cortes.py ep001-kodak --conferir
  python3 ferramentas/cortes.py ep001-kodak --trilha music/long-note-four.mp3

Os trechos ficam em scripts/<ep>/cortes.json: a frase em que o corte começa e a frase em que
termina, copiadas do roteiro. As cenas são redesenhadas na vertical, sem recortar o vídeo pronto.
Se houver desenho-x-vertical.jpg ao lado de desenho-x.jpg, o corte usa a versão em pé.
Nada é publicado.
"""
import argparse
import json
import re
import sys
from pathlib import Path

import montar
import narrar
from narrar import Erro
from verificar import verificar_licencas

RAIZ = Path(__file__).resolve().parent.parent
LARGURA, ALTURA = 1080, 1920
FOLGA = 0.15       # som antes da primeira palavra
CONVITE = 2.5      # segundos do cartão final
MAXIMO = 90.0
LINHA = 24         # letras por linha de legenda


class Vertical(montar.Desenho):
    gancho = ""

    def cartao(self, cena, so_ultimo=False):
        titulo, corpo = montar.dividir(cena["titulo"], 15), montar.dividir(cena["texto"], 26)
        gt, gc = self.w // 11, self.w // 19
        y = self.h * 0.42 - (len(titulo) * gt * 1.3 + (gc * 2 + len(corpo) * gc * 1.5 if corpo else 0)) / 2
        f = [f"color=c={self.cor['fundo']}:s={self.w}x{self.h}:r={self.fps}",
             f"trim=end_frame={1 if so_ultimo else cena['quadros']}", "format=gbrp"]
        for linha in titulo:
            f.append(self.texto(linha, gt, self.cor["dourado"], round(y)))
            y += gt * 1.3
        if corpo:
            f.append(f"drawbox=x=(iw-{self.w // 5})/2:y={round(y + gc * 0.6)}:w={self.w // 5}:h=4"
                     f":color={self.cor['dourado']}:t=fill")
            y += gc * 2
            for linha in corpo:
                f.append(self.texto(linha, gc, self.cor["branco"], round(y)))
                y += gc * 1.5
        f.append("scale=out_color_matrix=bt709:out_range=tv,format=yuv420p")
        return ",".join(f) + "[base]"

    def imagem(self, cena, proporcao, so_ultimo=False):
        # a foto aparece inteira, sobre ela mesma desfocada; só a bem estreita ocupa a tela
        return super().imagem({**cena, "inteira": proporcao > 0.62}, proporcao, so_ultimo)

    def sombra(self):
        """Escurece aos poucos o alto e o pé, para o título e a legenda aparecerem em qualquer foto."""
        return "max(0.85*clip((0.29-Y/H)/0.10,0,1),0.72*clip((Y/H-0.58)/0.12,0,1))"

    def legendas(self, cena, legendas):
        a0, n, f = cena["quadro"], cena["quadros"], []
        if not cena.get("convite"):
            for k, linha in enumerate(montar.dividir(self.gancho, 26)):
                f.append(self.texto(linha, 58, self.cor["dourado"], 210 + k * 76, ":borderw=6:bordercolor=black"))
        for ini, fim, texto in legendas:
            a, b = round(ini * self.fps) - a0, round(fim * self.fps) - a0
            if b <= 0 or a >= n:
                continue
            for k, linha in enumerate(narrar.quebrar(texto).split("\n")):
                f.append(self.texto(linha, 56, "white", 1340 + k * 76, ":borderw=7:bordercolor=black"
                                    f":enable='between(n,{max(a, 0)},{min(b, n) - 1})'"))
        return f


def na_vertical(cenas, pasta_img):
    """Troca o desenho pela versão em pé, quando existe: desenho-x.jpg por desenho-x-vertical.jpg."""
    for c in cenas:
        if c["tipo"] == "imagem":
            em_pe = Path(c["arquivo"]).stem + "-vertical" + Path(c["arquivo"]).suffix
            if (pasta_img / em_pe).is_file():
                c["arquivo"] = em_pe
    return cenas


def achar_trecho(corte, capitulos, nomes, linha, pasta_voz):
    """Devolve o começo e o fim do corte, em segundos da narração."""
    for (_, texto), nome, tempo in zip(capitulos, nomes, linha["capitulos"]):
        a, z = texto.find(corte["comeca"]), texto.find(corte["termina"])
        if a < 0 or z < 0:
            continue
        if texto.count(corte["comeca"]) > 1 or texto.count(corte["termina"]) > 1 or z < a:
            raise Erro(f"{corte['nome']}: frases repetidas ou fora de ordem no capítulo")
        palavras = json.loads((pasta_voz / f"{nome}.json").read_text(encoding="utf-8"))
        dentro = [m for m in narrar.alinhar(texto, palavras) if a <= m[0] < z + len(corte["termina"])]
        return max(0.0, tempo["inicio"] + dentro[0][1] - FOLGA), tempo["inicio"] + dentro[-1][2] + 0.35
    raise Erro(f"{corte['nome']}: as duas frases precisam existir, iguais, no mesmo capítulo")


def recortar(cenas, legendas, ini, fim):
    """Passa cenas e legendas do trecho para o tempo do corte, sem deixar cena curta demais."""
    limites = [c["inicio"] for c in cenas[1:]] + [float("inf")]
    dentro = [(c, max(c["inicio"], ini), min(f, fim)) for c, f in zip(cenas, limites)
              if c["inicio"] < fim and f > ini]
    uteis = [x for x in dentro if x[2] - x[1] >= montar.CENA_MINIMA + 0.2] or dentro[:1]
    novas = [{**c, "inicio": a - ini if k else 0.0, "corte": k == 0} for k, (c, a, _) in enumerate(uteis)]
    return novas, [(max(i, ini) - ini, min(f, fim) - ini, t) for i, f, t in legendas if i < fim and f > ini]


def main(argv=None):
    ap = argparse.ArgumentParser(description="Cria os Shorts de um episódio.")
    ap.add_argument("episodio")
    ap.add_argument("--conferir", action="store_true", help="mostra a duração; não renderiza")
    ap.add_argument("--so", metavar="NOME", help="só este corte")
    ap.add_argument("--trilha", type=Path, help="música registrada em music/licencas.csv")
    args = ap.parse_args(argv)
    ep = args.episodio
    if not re.fullmatch(r"ep\d{3}-[a-z0-9-]+", ep):
        raise Erro(f"nome de episódio fora do padrão ep001-tema: {ep}")
    config = json.loads((RAIZ / "config/producao.json").read_text(encoding="utf-8"))
    marca = json.loads((RAIZ / "config/marca.json").read_text(encoding="utf-8"))
    roteiro, pasta_voz, pasta_img = (RAIZ / "scripts" / ep / "roteiro.md", RAIZ / "narration" / ep,
                                     RAIZ / "assets" / ep)
    try:
        cortes = json.loads((roteiro.parent / "cortes.json").read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise Erro(f"falta scripts/{ep}/cortes.json") from None
    if args.so:
        cortes = [c for c in cortes if c["nome"] == args.so]
        if not cortes:
            raise Erro(f"corte não encontrado: {args.so}")
    for c in cortes:
        if not re.fullmatch(r"[a-z0-9-]+", c["nome"]):
            raise Erro(f"nome de corte inválido: {c['nome']}")

    narrar.LINHA, narrar.BLOCO = LINHA, 2 * LINHA  # legendas mais curtas, para a tela em pé
    cenas, legendas, _ = montar.planejar(roteiro, pasta_voz, config["voz"])
    capitulos = narrar.ler_roteiro(roteiro)
    nomes = [narrar.nome_do_capitulo(t, x, config["voz"]) for t, x in capitulos]
    linha = json.loads((pasta_voz / "linha-do-tempo.json").read_text(encoding="utf-8"))
    fps, erros = config["video"]["fps"], []
    if not args.conferir:
        verificar_licencas(RAIZ, f"assets/{ep}", erros)
        if args.trilha:
            if (RAIZ / "music").resolve() not in args.trilha.resolve().parents:
                erros.append("a trilha deve ficar em music/")
            verificar_licencas(RAIZ, "music", erros)
        if erros:
            raise Erro("material sem licença em ordem:\n" + "\n".join(erros))

    for corte in cortes:
        ini, fim = achar_trecho(corte, capitulos, nomes, linha, pasta_voz)
        total = fim - ini + CONVITE
        if total > MAXIMO:
            raise Erro(f"{corte['nome']}: {total:.0f} s; o limite é {MAXIMO:.0f} s")
        print(f"{corte['nome']}: {total:.1f} s - {corte['titulo']}", flush=True)
        if args.conferir:
            continue
        uso, textos = recortar(cenas, legendas, ini + montar.ABERTURA, fim + montar.ABERTURA)
        uso.append({"tipo": "cartao", "titulo": marca["nome"], "texto": "Documentário completo no canal",
                    "inicio": fim - ini, "corte": True, "capitulo": "Convite", "convite": True})
        montar.em_quadros(uso, total, fps)
        montar.conferir_imagens(na_vertical(uso, pasta_img), pasta_img)
        partes = RAIZ / "renders" / ep / ".partes" / corte["nome"]
        desenho = type("Corte", (Vertical,), {"gancho": corte["gancho"]})
        prontos = montar.renderizar(uso, montar.estender(textos), pasta_img, partes, LARGURA, ALTURA, fps,
                                    marca["cores"], desenho)
        voz = partes / "voz.wav"
        montar.rodar(["ffmpeg", "-nostdin", "-y", "-v", "error", "-ss", f"{ini:.3f}", "-t", f"{fim - ini:.3f}",
                      "-i", pasta_voz / "narracao.wav", voz], oque="o recorte da voz")
        saida = RAIZ / "shorts" / ep / f"{corte['nome']}.mp4"
        parcial = montar.juntar(prontos, partes, voz, args.trilha and args.trilha.resolve(), total, saida, 0)
        montar.conferir_video(parcial, LARGURA, ALTURA, total)
        parcial.replace(saida)
        print(f"Pronto: {saida.relative_to(RAIZ)}")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Erro as e:
        print(f"[ERRO] {e}", file=sys.stderr)
        sys.exit(1)
    except KeyboardInterrupt:
        sys.exit(130)
