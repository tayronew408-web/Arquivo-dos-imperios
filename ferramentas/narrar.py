#!/usr/bin/env python3
"""Gera a narração e as legendas de um episódio a partir do roteiro.

  python3 ferramentas/narrar.py ep001-kodak              gera só os capítulos novos ou alterados
  python3 ferramentas/narrar.py ep001-kodak --conferir   mostra capítulos e pendências, sem internet
  python3 ferramentas/narrar.py ep001-kodak --refazer 2  gera de novo o capítulo 2
  python3 ferramentas/narrar.py --teste                  usa o roteiro de exemplo

Precisa de edge-tts, FFmpeg e internet. O formato do roteiro está em docs/ROTEIRO.md.
"""
import argparse
import asyncio
import hashlib
import inspect
import json
import os
import re
import subprocess
import sys
import unicodedata
import wave
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
TAXA = 24000            # amostras por segundo do áudio do Edge-TTS
PAUSA = 0.8             # segundos de silêncio entre capítulos
PALAVRAS_POR_MIN = 140  # só para a estimativa do --conferir
LINHA = 42              # letras por linha de legenda
BLOCO = 2 * LINHA
DURACAO_MAX = 6.0


class Erro(Exception):
    """Problema explicado ao usuário, sem rastro técnico."""


# ---------- roteiro ----------

def ler_roteiro(caminho, marcar=None):
    """Devolve [(título, texto)]. '## ' abre capítulo; '>' e <!-- --> são notas não narradas.

    marcar: função que recebe o conteúdo de cada comentário e devolve o que fica no
    lugar dele. A montagem usa isso para saber em que ponto do texto entra cada cena."""
    try:
        bruto = Path(caminho).read_text(encoding="utf-8-sig")
    except FileNotFoundError:
        raise Erro(f"roteiro não encontrado: {caminho}\nVeja o formato em docs/ROTEIRO.md") from None
    except UnicodeDecodeError:
        raise Erro(f"o roteiro precisa estar em UTF-8: {caminho}") from None
    bruto = re.sub(r"<!--(.*?)-->", lambda m: marcar(m[1].strip()) if marcar else "", bruto, flags=re.S)
    capitulos = []
    for n, linha in enumerate(bruto.splitlines(), 1):
        linha = linha.strip()
        if linha.startswith("## "):
            capitulos.append((linha[3:].strip(), []))
        elif not linha or linha.startswith((">", "# ")):
            continue
        elif not capitulos:
            raise Erro(f"há texto antes do primeiro capítulo ('## Título'): {linha[:50]}")
        elif linha.startswith("#"):
            raise Erro(f"use só '# ' para o título e '## ' para capítulos: {linha[:50]}")
        else:
            capitulos[-1][1].append(linha)
    if not capitulos:
        raise Erro("o roteiro não tem capítulos ('## Título')")
    prontos = []
    for titulo, linhas in capitulos:
        texto = re.sub(r"\s+", " ", re.sub(r"[*`]", "", " ".join(linhas))).strip()
        if not re.search(r"\w", texto):
            raise Erro(f"capítulo sem texto: {titulo}")
        prontos.append((titulo, texto))
    return prontos


def nome_do_capitulo(titulo, texto, voz):
    """Mesmo texto e mesma voz dão o mesmo nome; mudou algo, muda o nome.

    Assim, versões antigas nunca são sobrescritas e trocar a ordem não refaz nada."""
    base = json.dumps([texto, voz["nome"], voz["rate"], voz["pitch"]], ensure_ascii=False)
    limpo = unicodedata.normalize("NFKD", titulo).encode("ascii", "ignore").decode().lower()
    slug = re.sub(r"[^a-z0-9]+", "-", limpo).strip("-")[:40].strip("-") or "capitulo"
    return f"{slug}-{hashlib.sha256(base.encode()).hexdigest()[:10]}"


# ---------- voz ----------

async def _falar(texto, voz):
    try:
        import edge_tts
    except ImportError:
        raise Erro("este Python não encontra o edge-tts. Nada foi instalado; "
                   "traga esta mensagem para avaliar.") from None
    opcoes = {"rate": voz["rate"], "pitch": voz["pitch"]}
    # versões novas marcam frases por padrão; as legendas precisam das palavras
    if "boundary" in inspect.signature(edge_tts.Communicate).parameters:
        opcoes["boundary"] = "WordBoundary"
    audio, palavras = bytearray(), []
    async for parte in edge_tts.Communicate(texto, voz["nome"], **opcoes).stream():
        if parte["type"] == "audio":
            audio += parte["data"]
        elif parte["type"] == "WordBoundary":
            ini = parte["offset"] / 1e7
            palavras.append([round(ini, 3), round(ini + parte["duration"] / 1e7, 3), parte["text"]])
    return bytes(audio), palavras


def gravar(caminho, dados):
    """Grava num temporário e troca no fim: uma queda no meio não deixa arquivo pela metade."""
    tmp = caminho.with_name(caminho.name + ".parcial")
    tmp.write_bytes(dados)
    os.replace(tmp, caminho)


def gerar_capitulo(pasta, nome, texto, voz):
    try:
        audio, palavras = asyncio.run(_falar(texto, voz))
    except Erro:
        raise
    except Exception as e:  # a biblioteca lança tipos variados de erro de rede
        raise Erro(f"o Edge-TTS falhou: {type(e).__name__}: {e}\n"
                   "Confira a internet e rode de novo: os capítulos prontos são mantidos.") from e
    if not audio:
        raise Erro("o Edge-TTS não devolveu áudio")
    if not palavras:
        raise Erro("o Edge-TTS não devolveu os tempos das palavras, necessários para as legendas")
    gravar(pasta / f"{nome}.mp3", audio)
    # o .json vai por último: a presença dele indica capítulo completo
    gravar(pasta / f"{nome}.json", (json.dumps(palavras, ensure_ascii=False) + "\n").encode())


def pronto(pasta, nome):
    mp3 = pasta / f"{nome}.mp3"
    return mp3.is_file() and mp3.stat().st_size > 0 and (pasta / f"{nome}.json").is_file()


# ---------- legendas ----------

def alinhar(texto, palavras):
    """Liga cada palavra falada à sua posição no roteiro, para a legenda ter pontuação.

    Devolve [(posição inicial, início, fim)]. O que não for achado é ignorado e
    fica coberto pela palavra vizinha."""
    achadas, cursor = [], 0
    minusculo = texto.lower() if len(texto.lower()) == len(texto) else texto
    for ini, fim, falado in palavras:
        # janela curta: evita que uma palavra repetida mais adiante engula o trecho
        pos = minusculo.find(falado.lower(), cursor, cursor + len(falado) + 60)
        if pos >= 0:
            achadas.append((pos, ini, fim))
            cursor = pos + len(falado)
    if not achadas:
        raise Erro("não foi possível alinhar a narração com o roteiro")
    # a primeira legenda sempre começa no início do texto
    return [(0, *achadas[0][1:]), *achadas[1:]]


def quebrar(texto):
    """Divide em até duas linhas parecidas."""
    if len(texto) <= LINHA:
        return texto
    cortes = [m.start() for m in re.finditer(" ", texto)]
    if not cortes:
        return texto
    c = min(cortes, key=lambda i: max(i, len(texto) - i - 1))
    return texto[:c] + "\n" + texto[c + 1:]


def blocos(texto, palavras):
    """Agrupa palavras em legendas [(início, fim, texto)], de preferência na pontuação."""
    marcas = alinhar(texto, palavras)
    # só corta em início de palavra; "guarda-chuva" pode vir em dois pedaços da voz
    marcas = [m for m in marcas if m[0] == 0 or texto[m[0] - 1].isspace()
              or (m[0] > 1 and texto[m[0] - 1] in "\"'“‘(—" and texto[m[0] - 2].isspace())]
    # puxa a abertura de aspas ou parênteses para junto da palavra
    marcas = [(p - 1 if p and not texto[p - 1].isspace() else p, i, f) for p, i, f in marcas]
    limites = [m[0] for m in marcas[1:]] + [len(texto)]
    saida, a = [], 0
    while a < len(marcas):
        melhor = b = a
        while b < len(marcas):
            trecho = texto[marcas[a][0]:limites[b]].strip()
            if b > a and (len(trecho) > BLOCO or marcas[b][2] - marcas[a][1] > DURACAO_MAX):
                break
            if re.search(r"[.!?…][\"'”’)]*$", trecho):  # fim de frase
                melhor = b
                break
            if trecho[-1:] in ",;:—" and len(trecho) >= LINHA // 2:
                melhor = b
            b += 1
        else:
            melhor = len(marcas) - 1
        if melhor == a and b > a + 1:
            melhor = b - 1  # nenhuma pontuação no caminho: usa o que coube
        saida.append((marcas[a][1], marcas[melhor][2],
                      texto[marcas[a][0]:limites[melhor]].strip()))
        a = melhor + 1
    return saida


def montar_srt(legendas):
    def tempo(s):
        ms = round(s * 1000)
        return f"{ms // 3600000:02}:{ms // 60000 % 60:02}:{ms // 1000 % 60:02},{ms % 1000:03}"
    partes = []
    for n, (ini, fim, texto) in enumerate(legendas):
        # mantém a legenda um pouco mais na tela, sem invadir a próxima
        limite = legendas[n + 1][0] if n + 1 < len(legendas) else fim + 0.3
        fim = max(min(fim + 0.3, limite), ini + 0.001)
        partes.append(f"{n + 1}\n{tempo(ini)} --> {tempo(fim)}\n{quebrar(texto)}\n")
    return "\n".join(partes)


# ---------- montagem do áudio ----------

def decodificar(mp3):
    try:
        r = subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-i", str(mp3), "-f", "s16le",
                            "-ar", str(TAXA), "-ac", "1", "-"], capture_output=True)
    except FileNotFoundError:
        raise Erro("ffmpeg não encontrado") from None
    if r.returncode or not r.stdout:
        motivo = r.stderr.decode(errors="replace").strip().splitlines()
        raise Erro(f"o FFmpeg não leu {mp3.name}: {motivo[-1] if motivo else r.returncode}")
    return r.stdout


def montar(pasta, saida_srt, capitulos, nomes):
    """Junta os capítulos num WAV e grava legendas e linha do tempo com os tempos exatos."""
    silencio = b"\0\0" * round(PAUSA * TAXA)
    linha, legendas, amostras = [], [], 0
    parcial = pasta / "narracao.wav.parcial"
    with wave.open(str(parcial), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(TAXA)
        for n, ((titulo, texto), nome) in enumerate(zip(capitulos, nomes)):
            if n:
                w.writeframes(silencio)
                amostras += len(silencio) // 2
            som = decodificar(pasta / f"{nome}.mp3")
            inicio = amostras / TAXA
            w.writeframes(som)
            amostras += len(som) // 2
            palavras = json.loads((pasta / f"{nome}.json").read_text(encoding="utf-8"))
            legendas += [(inicio + i, inicio + f, t) for i, f, t in blocos(texto, palavras)]
            linha.append({"capitulo": n + 1, "titulo": titulo, "audio": f"{nome}.mp3",
                          "inicio": round(inicio, 3), "fim": round(amostras / TAXA, 3)})
    os.replace(parcial, pasta / "narracao.wav")
    gravar(saida_srt, montar_srt(legendas).encode())
    dados = {"duracao": round(amostras / TAXA, 3), "pausa": PAUSA, "capitulos": linha}
    gravar(pasta / "linha-do-tempo.json",
           (json.dumps(dados, ensure_ascii=False, indent=2) + "\n").encode())
    return amostras / TAXA


# ---------- comando ----------

def minutos(s):
    return f"{int(s // 60)} min {int(s % 60):02} s"


def main(argv=None):
    ap = argparse.ArgumentParser(description="Gera a narração e as legendas de um episódio.")
    ap.add_argument("episodio", nargs="?", help="por exemplo: ep001-kodak")
    ap.add_argument("--teste", action="store_true", help="usa docs/roteiro-exemplo.md")
    ap.add_argument("--conferir", action="store_true", help="só mostra a situação; não gera nada")
    ap.add_argument("--refazer", type=int, action="append", default=[], metavar="N",
                    help="gera de novo o capítulo N (pode repetir)")
    args = ap.parse_args(argv)
    if bool(args.episodio) == args.teste:
        ap.error("informe um episódio ou use --teste")

    if args.teste:
        roteiro = RAIZ / "docs/roteiro-exemplo.md"
        pasta = RAIZ / "previews/teste-voz"
        srt = pasta / "teste-voz.srt"
    else:
        ep = args.episodio
        if not re.fullmatch(r"ep\d{3}-[a-z0-9-]+", ep):
            raise Erro(f"nome de episódio fora do padrão ep001-tema: {ep}")
        roteiro = RAIZ / "scripts" / ep / "roteiro.md"
        pasta = RAIZ / "narration" / ep
        srt = RAIZ / "subtitles" / ep / f"{ep}.srt"

    config = json.loads((RAIZ / "config/producao.json").read_text(encoding="utf-8"))
    voz = config["voz"]
    capitulos = ler_roteiro(roteiro)
    nomes = [nome_do_capitulo(t, x, voz) for t, x in capitulos]
    for n in args.refazer:
        if not 1 <= n <= len(capitulos):
            raise Erro(f"capítulo {n} não existe; o roteiro tem {len(capitulos)}")

    total = sum(len(x.split()) for _, x in capitulos)
    print(f"{len(capitulos)} capítulos, {total} palavras, cerca de "
          f"{minutos(total / PALAVRAS_POR_MIN * 60)} (estimativa)")
    minimo, maximo = config["roteiro_palavras"]
    if not args.teste and not minimo <= total <= maximo:
        print(f"[AVISO] a meta é de {minimo} a {maximo} palavras")

    if not args.conferir:
        pasta.mkdir(parents=True, exist_ok=True)
        srt.parent.mkdir(parents=True, exist_ok=True)
    feitos = set()
    for n, ((titulo, texto), nome) in enumerate(zip(capitulos, nomes), 1):
        tem = pronto(pasta, nome)
        if args.conferir:
            print(f"  {n}. {titulo}: {len(texto.split())} palavras, {'pronto' if tem else 'pendente'}")
        elif nome not in feitos and (n in args.refazer or not tem):
            print(f"  {n}. {titulo}: gerando...", flush=True)
            gerar_capitulo(pasta, nome, texto, voz)
            feitos.add(nome)
        else:
            print(f"  {n}. {titulo}: mantido")
    if args.conferir:
        return 0

    duracao = montar(pasta, srt, capitulos, nomes)
    print(f"Duração real: {minutos(duracao)}")
    print(f"Narração: {(pasta / 'narracao.wav').relative_to(RAIZ)}")
    print(f"Legendas: {srt.relative_to(RAIZ)}")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Erro as e:
        print(f"[ERRO] {e}", file=sys.stderr)
        sys.exit(1)
    except KeyboardInterrupt:
        print("\nInterrompido. Os capítulos prontos foram mantidos.", file=sys.stderr)
        sys.exit(130)
