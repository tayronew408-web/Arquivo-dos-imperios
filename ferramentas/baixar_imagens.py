#!/usr/bin/env python3
"""Baixa as imagens registradas em assets/<episódio>/licencas.csv.

  python3 ferramentas/baixar_imagens.py ep001-kodak

As imagens não vão para o GitHub; o registro de licença vai, e este programa
recupera os arquivos a partir dele. Aceita links da Biblioteca do Congresso dos
EUA e do Wikimedia Commons. O que já existe na pasta não é tocado.
"""
import csv
import http.client
import json
import re
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
COMMONS = "https://commons.wikimedia.org/wiki/File:"
CONGRESSO = "https://www.loc.gov/item/"
LARGURA = 1920        # no Commons, só tamanhos padronizados são aceitos
LIMITE_TIFF = 30_000_000  # acima disso, usa a versão JPG, para poupar dados do celular
PAUSA = 3
FALHAS = (OSError, http.client.HTTPException, ValueError, KeyError)


class Recusado(Exception):
    """O site pediu para parar. Insistir só prolonga o bloqueio."""


def pedir(url, tentativas=3):
    pedido = urllib.request.Request(url, headers={"User-Agent": "arquivo-documental/1.0"})
    for t in range(tentativas):
        try:
            with urllib.request.urlopen(pedido, timeout=60) as r:
                return r.read()
        except urllib.error.HTTPError as e:
            if e.code in (403, 429):
                raise Recusado(f"o site recusou o pedido (código {e.code})") from None
            if e.code < 500 or t == tentativas - 1:
                raise
        except (OSError, http.client.HTTPException):
            if t == tentativas - 1:
                raise
        time.sleep(PAUSA * (t + 1))


def do_commons(link):
    nome = urllib.parse.quote(urllib.parse.unquote(link[len(COMMONS):]))
    return pedir(f"https://commons.wikimedia.org/wiki/Special:FilePath/{nome}?width={LARGURA}")


def escolher(item):
    """Entre os arquivos do item, prefere o original em TIFF; se for pesado, o maior JPG."""
    arquivos = [f for r in item["resources"] for g in r["files"]
                for f in (g if isinstance(g, list) else [g]) if f.get("url")]
    tiffs = [f for f in arquivos if f.get("mimetype") == "image/tiff"
             and 0 < (f.get("size") or 0) <= LIMITE_TIFF]
    jpgs = [f for f in arquivos if f.get("mimetype") == "image/jpeg"]
    if not tiffs and not jpgs:
        raise ValueError("o item não tem imagem para baixar")
    return max(tiffs or jpgs, key=lambda f: f.get("width") or f.get("size") or 0)["url"]


def do_congresso(link):
    return pedir(escolher(json.loads(pedir(link.rstrip("/") + "/?fo=json"))))


def gravar(dados, destino):
    """Grava só depois de pronto. O TIFF vira JPG, sem a borda do negativo."""
    parcial = destino.with_name(destino.name + ".parcial")
    if dados.startswith((b"II*\0", b"MM\0*")):
        bruto = destino.with_name(destino.name + ".tif.parcial")
        bruto.write_bytes(dados)
        try:
            r = subprocess.run(
                ["ffmpeg", "-nostdin", "-y", "-v", "error", "-f", "tiff_pipe", "-i", str(bruto),
                 "-vf", "crop=iw*0.92:ih*0.92,scale='min(2560,iw)':-2", "-frames:v", "1",
                 "-c:v", "mjpeg", "-q:v", "2", "-pix_fmt", "yuvj444p", "-f", "image2pipe", str(parcial)],
                capture_output=True)
        finally:
            bruto.unlink()
        if r.returncode:
            parcial.unlink(missing_ok=True)
            raise ValueError("o FFmpeg não converteu o original: " + r.stderr.decode(errors="replace")[-200:])
    elif dados.startswith((b"\xff\xd8\xff", b"\x89PNG\r\n")):
        parcial.write_bytes(dados)
    else:
        raise ValueError("o que chegou não é uma imagem")
    parcial.replace(destino)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if len(argv) != 1 or not re.fullmatch(r"ep\d{3}-[a-z0-9-]+", argv[0]):
        print("Uso: python3 ferramentas/baixar_imagens.py ep001-kodak", file=sys.stderr)
        return 2
    pasta = RAIZ / "assets" / argv[0]
    try:
        with open(pasta / "licencas.csv", encoding="utf-8-sig", newline="") as f:
            linhas = list(csv.DictReader(f))
    except FileNotFoundError:
        print(f"[ERRO] falta assets/{argv[0]}/licencas.csv", file=sys.stderr)
        return 1
    faltam, recusou = [], set()
    for linha in linhas:
        nome, link = linha["arquivo"].strip(), linha["link"].strip()
        destino = pasta / nome
        if Path(nome).name != nome or not nome:
            print(f"[ERRO] nome de arquivo inválido: {nome!r}")
            faltam.append((nome, link))
            continue
        if destino.exists():
            print(f"[OK] {nome}: já existe")
            continue
        site = next((s for s in (COMMONS, CONGRESSO) if link.startswith(s)), None)
        try:
            if site is None:
                raise ValueError("site sem download automático")
            if site in recusou:
                raise ValueError("pulada, porque o site está recusando pedidos")
            gravar(do_commons(link) if site == COMMONS else do_congresso(link), destino)
            print(f"[OK] {nome}: {destino.stat().st_size // 1024} KB", flush=True)
            time.sleep(PAUSA)
        except (Recusado, *FALHAS) as e:
            if isinstance(e, Recusado):
                recusou.add(site)
            print(f"[ERRO] {nome}: {e}", flush=True)
            faltam.append((nome, link))
    if faltam:
        print(f"\nFaltam {len(faltam)} imagem(ns). Tente de novo mais tarde, ou abra o link no "
              f"navegador e salve em assets/{argv[0]}/ com o nome indicado:")
        for nome, link in faltam:
            print(f"  {nome}\n    {link}")
    return 1 if faltam else 0


if __name__ == "__main__":
    sys.exit(main())
