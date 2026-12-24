#!/usr/bin/env python3
"""Cria a thumbnail do episódio, 1280x720, em preto e dourado.

  python3 ferramentas/capa.py ep001-kodak

Lê thumbnails/<episódio>/capa.json e grava thumbnails/<episódio>/capa.jpg:
  imagem   arquivo de assets/<episódio>/, registrado em licencas.csv
  largura  largura da imagem na capa, em pontos
  x, y     posição do canto da imagem (y negativo corta o alto)
  linhas   até 3 linhas curtas; a última sai em dourado
"""
import csv
import json
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
FONTES = ["assets/marca/fonte.ttf", "/system/fonts/NotoSerif-Bold.ttf",
          "/usr/share/fonts/truetype/dejavu/DejaVuSerif-Bold.ttf",
          "/usr/share/fonts/truetype/liberation/LiberationSerif-Bold.ttf"]
MARGEM = 56
ESPACO_TEXTO = 640


class Erro(Exception):
    pass


def filtro(dados, cores, w, h, selo):
    """Monta o filtro do FFmpeg e os textos, que vão em arquivos."""
    cor = {k: "0x" + v.lstrip("#") for k, v in cores.items()}
    linhas = [l.strip() for l in dados["linhas"] if l.strip()]
    if not 1 <= len(linhas) <= 3 or sum(map(len, linhas)) > 30:
        raise Erro("use de 1 a 3 linhas e no máximo 30 letras: a capa é vista pequena, no celular")
    largura, x, y = (int(dados[k]) for k in ("largura", "x", "y"))
    # maiúsculas serifadas em negrito ocupam até 0,86 da altura; com isso, sempre cabem
    tam = min(h // 5, int(ESPACO_TEXTO / (0.86 * max(map(len, linhas)))))
    textos = {f"t{i}.txt": l for i, l in enumerate(linhas)}
    textos["selo.txt"] = selo
    f = (f"color=c={cor['fundo']}:s={w}x{h},trim=end_frame=1,format=gbrp[fundo];"
         f"[0:v]scale={largura}:-2,format=gbrp,eq=saturation=1.15,"
         f"curves=r='0/0.03 0.5/0.24 0.8/0.86 1/1':g='0/0.05 0.5/0.24 1/0.9':b='0/0.08 0.5/0.3 1/0.8',"
         f"format=gbrap,geq=r='r(X,Y)':g='g(X,Y)':b='b(X,Y)':a='255*clip(X/{largura // 4},0,1)'[foto];"
         f"[fundo][foto]overlay={x}:{y}:format=gbrp,vignette=PI/5,format=gbrp")
    topo = (h - len(linhas) * tam * 1.16) / 2
    for i in range(len(linhas)):
        c = cor["dourado"] if i == len(linhas) - 1 else cor["branco"]
        f += (f",drawtext=fontfile=fonte.ttf:textfile=t{i}.txt:expansion=none:fontsize={tam}:fontcolor={c}"
              f":borderw=5:bordercolor={cor['fundo']}:x={MARGEM}:y={round(topo + i * tam * 1.16)}+{tam}-ascent")
    f += (f",drawbox=x={MARGEM}:y=54:w=70:h=4:color={cor['dourado']}:t=fill"
          f",drawtext=fontfile=fonte.ttf:textfile=selo.txt:expansion=none:fontsize=26:fontcolor={cor['dourado']}"
          f":x={MARGEM}:y=72,drawbox=x=0:y=0:w=iw:h=ih:color={cor['dourado']}:t=6")
    return f, textos


def criar(raiz, ep):
    marca = json.loads((raiz / "config/marca.json").read_text(encoding="utf-8"))
    medida = json.loads((raiz / "config/producao.json").read_text(encoding="utf-8"))["thumbnail"]
    pasta = raiz / "thumbnails" / ep
    try:
        dados = json.loads((pasta / "capa.json").read_text(encoding="utf-8"))
        with open(raiz / "assets" / ep / "licencas.csv", encoding="utf-8-sig", newline="") as f:
            registradas = {l["arquivo"].strip() for l in csv.DictReader(f)}
        if dados["imagem"] not in registradas:
            raise Erro(f"{dados['imagem']} não está em licencas.csv")
        grafo, textos = filtro(dados, marca["cores"], medida["largura"], medida["altura"], marca["nome"])
    except FileNotFoundError as e:
        raise Erro(f"falta o arquivo {e.filename}") from None
    except (KeyError, ValueError) as e:
        raise Erro(f"capa.json incompleto ou inválido: {e}") from None
    imagem = raiz / "assets" / ep / dados["imagem"]
    if not imagem.is_file():
        raise Erro(f"falta a imagem {dados['imagem']}; rode ferramentas/baixar_imagens.py {ep}")
    fonte = next((p for p in (Path(f) if f[0] == "/" else raiz / f for f in FONTES) if p.is_file()), None)
    if fonte is None:
        raise Erro("nenhuma fonte de letra encontrada; coloque uma em assets/marca/fonte.ttf")
    with tempfile.TemporaryDirectory() as t:
        shutil.copyfile(fonte, Path(t) / "fonte.ttf")
        for nome, texto in textos.items():
            (Path(t) / nome).write_text(texto, encoding="utf-8")
        try:
            r = subprocess.run(["ffmpeg", "-nostdin", "-y", "-v", "error", "-i", str(imagem.resolve()),
                                "-filter_complex", grafo, "-frames:v", "1", "-q:v", "2", "-pix_fmt",
                                "yuvj444p", "capa.jpg"], cwd=t, capture_output=True)
        except FileNotFoundError:
            raise Erro("ffmpeg não encontrado") from None
        if r.returncode:
            raise Erro("o FFmpeg falhou:\n" + r.stderr.decode(errors="replace")[-600:])
        parcial = pasta / "capa.jpg.parcial"
        shutil.copyfile(Path(t) / "capa.jpg", parcial)
        parcial.replace(pasta / "capa.jpg")
    return pasta / "capa.jpg"


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if len(argv) != 1 or not re.fullmatch(r"ep\d{3}-[a-z0-9-]+", argv[0]):
        print("Uso: python3 ferramentas/capa.py ep001-kodak", file=sys.stderr)
        return 2
    try:
        print(f"[OK] {criar(RAIZ, argv[0]).relative_to(RAIZ)}")
        return 0
    except Erro as e:
        print(f"[ERRO] {e}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
