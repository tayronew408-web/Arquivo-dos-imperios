#!/usr/bin/env python3
"""Monta o vídeo de um episódio: cenas, movimento, transições, legendas e trilha.

  python3 ferramentas/montar.py --teste                  vídeo de exemplo, sem imagens de terceiros
  python3 ferramentas/montar.py ep001-kodak --conferir   lista as cenas e os tempos, sem renderizar
  python3 ferramentas/montar.py ep001-kodak              prévia dos primeiros 45 segundos
  python3 ferramentas/montar.py ep001-kodak --aprovar    registra que o dono aprovou a prévia
  python3 ferramentas/montar.py ep001-kodak --completo   vídeo inteiro (exige a aprovação)

Opções: --altura 720 (mais leve), --trilha music/arquivo.mp3, --sem-legendas.
Rode antes o narrar.py. As cenas são marcadas no roteiro: ver docs/ROTEIRO.md.
"""
import argparse
import hashlib
import json
import re
import shutil
import subprocess
import sys
import textwrap
from datetime import datetime
from pathlib import Path

import narrar
from narrar import Erro, minutos
from verificar import verificar_licencas

RAIZ = Path(__file__).resolve().parent.parent
ABERTURA = 4.0
ENCERRAMENTO = 6.0
PREVIA = 45.0
FUSAO = 0.5        # segundos de cada transição
CENA_MINIMA = 1.0
CENA_LONGA = 20.0
VERSAO = 1         # aumente ao mudar o visual, para não reaproveitar cenas antigas
MOVIMENTOS = ["aproximar", "afastar", "esquerda", "direita", "parado"]
FONTES = ["assets/marca/fonte.ttf", "/system/fonts/NotoSerif-Bold.ttf",
          "/system/fonts/NotoSerif-Regular.ttf", "/system/fonts/Roboto-Regular.ttf",
          "/usr/share/fonts/truetype/dejavu/DejaVuSerif-Bold.ttf",
          "/usr/share/fonts/truetype/liberation/LiberationSerif-Bold.ttf"]


def rodar(cmd, pasta=None, oque="o FFmpeg"):
    try:
        r = subprocess.run([str(c) for c in cmd], cwd=pasta, capture_output=True,
                           stdin=subprocess.DEVNULL)
    except FileNotFoundError:
        raise Erro(f"{cmd[0]} não encontrado") from None
    if r.returncode:
        linhas = r.stderr.decode(errors="replace").strip().splitlines()
        dica = " (o sistema encerrou o programa; tente --altura 720)" if r.returncode in (-9, 137) else ""
        raise Erro(f"{oque} falhou, código {r.returncode}{dica}:\n" + "\n".join(linhas[-3:]))
    return r.stdout.decode(errors="replace")


# ---------- cenas ----------

def interpretar(comentario):
    """Converte o comentário do roteiro em cena, ou devolve None se for só uma nota."""
    m = re.fullmatch(r"(imagem|cart[aã]o)\s*:\s*(.*)", comentario, re.S | re.I)
    if not m:
        return None
    partes = [re.sub(r"\s+", " ", p).strip() for p in m[2].split("|")]
    if not partes[0]:
        raise Erro(f"cena vazia no roteiro: <!-- {comentario} -->")
    if m[1].lower() != "imagem":
        if len(partes) > 2:
            raise Erro(f"o cartão aceita só título e texto: <!-- {comentario} -->")
        return {"tipo": "cartao", "titulo": partes[0], "texto": partes[1] if len(partes) > 1 else ""}
    cena = {"tipo": "imagem", "arquivo": partes[0], "movimento": None, "inteira": None}
    for p in (x.lower() for x in partes[1:]):
        if p in MOVIMENTOS:
            cena["movimento"] = p
        elif p in ("inteira", "preencher"):
            cena["inteira"] = p == "inteira"
        else:
            raise Erro(f"opção desconhecida na imagem {partes[0]}: {p}\n"
                       f"Use: {', '.join(MOVIMENTOS)}, inteira ou preencher")
    return cena


def ler_cenas(roteiro, capitulos):
    """Devolve, por capítulo, [(posição no texto narrado, cena)]."""
    achadas = []

    def marcar(comentario):
        cena = interpretar(comentario)
        if cena is None:
            return ""
        achadas.append(cena)
        return f" \ue000{len(achadas) - 1}\ue001 "

    saida = []
    for (_, marcado), (titulo, texto) in zip(narrar.ler_roteiro(roteiro, marcar), capitulos):
        cenas, limpo = [], ""
        for i, parte in enumerate(re.split("\ue000(\\d+)\ue001", marcado)):
            if i % 2:
                cenas.append((len(limpo) + bool(limpo), achadas[int(parte)]))
            elif parte.strip():
                limpo += (" " if limpo else "") + parte.strip()
        if limpo != texto:
            raise Erro(f"há uma cena no meio de uma palavra ou junto da pontuação, no capítulo: {titulo}")
        saida.append(cenas)
    return saida


def planejar(roteiro, pasta_voz, voz):
    """Junta roteiro, narração e cenas numa lista única com o início de cada cena."""
    capitulos = narrar.ler_roteiro(roteiro)
    nomes = [narrar.nome_do_capitulo(t, x, voz) for t, x in capitulos]
    try:
        linha = json.loads((pasta_voz / "linha-do-tempo.json").read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise Erro("a narração ainda não foi gerada; rode antes o narrar.py") from None
    if [c["audio"] for c in linha["capitulos"]] != [f"{n}.mp3" for n in nomes]:
        raise Erro("o roteiro ou a voz mudou depois da narração; rode o narrar.py de novo")
    if not (pasta_voz / "narracao.wav").is_file():
        raise Erro("falta narracao.wav; rode o narrar.py de novo")

    cenas, legendas = [], []
    for (titulo, texto), nome, tempo, do_cap in zip(
            capitulos, nomes, linha["capitulos"], ler_cenas(roteiro, capitulos)):
        palavras = json.loads((pasta_voz / f"{nome}.json").read_text(encoding="utf-8"))
        marcas = narrar.alinhar(texto, palavras)
        inicio = ABERTURA + tempo["inicio"]
        legendas += [(inicio + i, inicio + f, t) for i, f, t in narrar.blocos(texto, palavras)]
        if not do_cap or do_cap[0][0] > 0:  # sem cena no começo: abre com o nome do capítulo
            do_cap = [(0, {"tipo": "cartao", "titulo": titulo, "texto": ""}), *do_cap]
        for k, (pos, cena) in enumerate(do_cap):
            quando = 0.0 if pos == 0 else next((i for p, i, _ in marcas if p >= pos), None)
            if quando is None:
                raise Erro(f"cena depois do fim do texto, no capítulo: {titulo}")
            cenas.append({**cena, "inicio": inicio + quando, "corte": k == 0, "capitulo": titulo})
    fim = ABERTURA + linha["duracao"]
    return cenas, legendas, fim


def com_marca(cenas, fim, marca):
    """Acrescenta abertura e encerramento."""
    return ([{"tipo": "cartao", "titulo": marca["nome"], "texto": marca["slogan"], "inicio": 0.0,
              "corte": True, "capitulo": "Abertura"}, *cenas,
             {"tipo": "cartao", "titulo": marca["nome"],
              "texto": "Inscreva-se para conhecer as próximas histórias.", "inicio": fim,
              "corte": True, "capitulo": "Encerramento"}], fim + ENCERRAMENTO)


def em_quadros(cenas, total, fps):
    """Converte tempos em quadros inteiros: a soma das cenas é exata, sem perder a sincronia."""
    pontos = [round(c["inicio"] * fps) for c in cenas] + [round(total * fps)]
    for c, a, b in zip(cenas, pontos, pontos[1:]):
        if b - a < CENA_MINIMA * fps:
            raise Erro(f"cena curta demais ({(b - a) / fps:.1f} s) em {c['capitulo']}: "
                       f"{c.get('arquivo') or c['titulo']}. Afaste as marcações no roteiro")
        c["quadro"], c["quadros"] = a, b - a
    return cenas


def achar_fonte():
    for f in FONTES:
        p = Path(f) if f.startswith("/") else RAIZ / f
        if p.is_file():
            return p
    raise Erro("nenhuma fonte de letra encontrada; coloque uma em assets/marca/fonte.ttf")


# ---------- desenho ----------

def dividir(texto, largura):
    """Quebra em linhas de tamanho parecido, sem deixar uma palavra sozinha no fim."""
    linhas = textwrap.wrap(texto, largura)
    while len(linhas) > 1 and largura > 1:
        largura -= 1
        novas = textwrap.wrap(texto, largura, break_long_words=False)
        if len(novas) > len(linhas) or max(map(len, novas)) > largura:
            break
        linhas = novas
    return linhas


class Desenho:
    """Monta os filtros do FFmpeg. Textos vão em arquivos, para não haver caracteres a escapar."""

    def __init__(self, largura, altura, fps, cores):
        self.w, self.h, self.fps = largura, altura, fps
        self.cor = {k: "0x" + v.lstrip("#") for k, v in cores.items()}
        self.textos = {}

    def texto(self, linha, tamanho, cor, y, extra=""):
        nome = f"t{len(self.textos)}.txt"
        self.textos[nome] = linha
        return (f"drawtext=fontfile=fonte.ttf:textfile={nome}:expansion=none:fontsize={tamanho}"
                f":fontcolor={cor}:x=(w-text_w)/2:y={y}{extra}")

    def cartao(self, cena, so_ultimo=False):
        # letras largas: 0,62 da altura por caractere cabe com folga nas fontes serifadas
        titulo = dividir(cena["titulo"], 24)
        corpo = dividir(cena["texto"], 44)
        gt, gc = self.h // 13, self.h // 24
        altura = len(titulo) * gt * 1.3 + (gc * 2 + len(corpo) * gc * 1.5 if corpo else 0)
        y = (self.h - altura) / 2 - self.h * 0.04
        # o trim é essencial: sem ele a cor não tem fim e o FFmpeg enche a memória
        f = [f"color=c={self.cor['fundo']}:s={self.w}x{self.h}:r={self.fps}",
             f"trim=end_frame={1 if so_ultimo else cena['quadros']}", "format=gbrp"]
        for linha in titulo:
            f.append(self.texto(linha, gt, self.cor["dourado"], round(y)))
            y += gt * 1.3
        if corpo:
            f.append(f"drawbox=x=(iw-{self.w // 8})/2:y={round(y + gc * 0.6)}:w={self.w // 8}"
                     f":h={max(2, self.h // 360)}:color={self.cor['dourado']}:t=fill")
            y += gc * 2
            for linha in corpo:
                f.append(self.texto(linha, gc, self.cor["branco"], round(y)))
                y += gc * 1.5
        f.append("scale=out_color_matrix=bt709:out_range=tv,format=yuv420p")
        return ",".join(f) + "[base]"

    def imagem(self, cena, proporcao, so_ultimo=False):
        n = 1 if so_ultimo else cena["quadros"]
        w2, h2 = self.w * 2, self.h * 2  # o dobro do tamanho evita tremor no movimento lento
        inteira = cena["inteira"]
        if inteira is None:  # retratos e panorâmicas seriam muito cortados
            inteira = not 1.25 <= proporcao <= 2.4
        cor = ":out_color_matrix=bt709:out_range=tv"
        if inteira:
            pre = (f"[0:v]split[a][b];"
                   f"[a]scale={self.w // 4}:{self.h // 4}:force_original_aspect_ratio=increase{cor},"
                   f"crop={self.w // 4}:{self.h // 4},format=yuv444p,boxblur=8:2,"
                   f"eq=brightness=-0.25:saturation=0.5,scale={w2}:{h2},setsar=1[fundo];"
                   f"[b]scale={w2}:{h2}:force_original_aspect_ratio=decrease{cor},format=yuv444p,"
                   f"setsar=1[foto];[fundo][foto]overlay=(W-w)/2:(H-h)/2:format=yuv444,")
        else:
            pre = (f"[0:v]scale={w2}:{h2}:force_original_aspect_ratio=increase{cor},"
                   f"crop={w2}:{h2},setsar=1,")
        mov = cena["movimento"] or MOVIMENTOS[hashlib.sha256(cena["arquivo"].encode()).digest()[0] % 2]
        p = "1" if so_ultimo else f"on/{n - 1}"  # de 0, no começo, a 1, no fim
        cx, cy = "(iw-iw/zoom)/2", "(ih-ih/zoom)/2"
        z, x = {"aproximar": (f"1+0.1*{p}", cx), "afastar": (f"1.1-0.1*{p}", cx),
                "esquerda": ("1.1", f"(iw-iw/zoom)*(1-{p})"), "direita": ("1.1", f"(iw-iw/zoom)*{p}"),
                "parado": ("1", "0")}[mov]
        # os desenhos próprios já têm fundo escuro; a sombra só apagaria o texto deles
        sombra = "0" if cena["arquivo"].startswith("desenho-") else self.sombra()
        return (pre + f"format=yuv444p,zoompan=z='{z}':x='{x}':y='{cy}':d={n}"
                f":s={self.w}x{self.h}:fps={self.fps},format=yuv420p[mov];"
                f"color=black:s={self.w}x{self.h}:r={self.fps},trim=end_frame=1,format=yuva420p,"
                f"geq=lum=0:cb=128:cr=128:a='255*{sombra}'[sombra];"
                f"[mov][sombra]overlay=repeatlast=1,format=yuv420p[base]")

    def sombra(self):
        """Escurece aos poucos o pé da foto, para a legenda branca aparecer em fundo claro."""
        return "0.72*clip((Y/H-0.66)/0.22,0,1)"

    def legendas(self, cena, legendas):
        """Desenha as legendas da cena, quadro a quadro."""
        a0, n, f = cena["quadro"], cena["quadros"], []
        tam = self.h // 22
        for ini, fim, texto in legendas:
            a, b = round(ini * self.fps) - a0, round(fim * self.fps) - a0
            if b <= 0 or a >= n:
                continue
            linhas = narrar.quebrar(texto).split("\n")
            for k, linha in enumerate(linhas):
                y = round(self.h * 0.93 - (len(linhas) - k) * tam * 1.3)
                f.append(self.texto(linha, tam, "white", y,
                                    f":borderw={max(2, tam // 14)}:bordercolor=black"
                                    f":enable='between(n,{max(a, 0)},{min(b, n) - 1})'"))
        return f


def estender(legendas):
    """Mesma regra do .srt: a legenda fica até 0,3 s a mais, sem invadir a próxima."""
    return [(i, min(f + 0.3, legendas[k + 1][0]) if k + 1 < len(legendas) else f + 0.3, t)
            for k, (i, f, t) in enumerate(legendas)]


def conferir_imagens(cenas, pasta_img):
    """Recusa imagem lisa: costuma ser um quadro provisório esquecido na pasta."""
    lisas = []
    for nome in sorted({c["arquivo"] for c in cenas if c["tipo"] == "imagem"}):
        r = subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-i", str(pasta_img / nome), "-frames:v", "1",
                            "-vf", "scale=64:64,format=gray", "-f", "rawvideo", "-"], capture_output=True)
        if r.returncode or not r.stdout:
            raise Erro(f"o FFmpeg não leu a imagem {nome}")
        if max(r.stdout) - min(r.stdout) < 16:
            lisas.append(nome)
    if lisas:
        raise Erro("imagem lisa, sem conteúdo (provisória?): " + ", ".join(lisas))


def renderizar(cenas, legendas, pasta_img, partes, largura, altura, fps, cores, desenho=Desenho):
    """Renderiza uma cena por vez e reaproveita as que não mudaram. Devolve os arquivos."""
    partes.mkdir(parents=True, exist_ok=True)
    fonte = achar_fonte()
    dados_fonte = fonte.read_bytes()
    if not (partes / "fonte.ttf").is_file() or (partes / "fonte.ttf").read_bytes() != dados_fonte:
        shutil.copyfile(fonte, partes / "fonte.ttf")
    anterior, prontos = "", []
    k = round(FUSAO * fps)
    for num, cena in enumerate(cenas):
        n = cena["quadros"]
        d = desenho(largura, altura, fps, cores)
        entradas, extra = [], b""
        if cena["tipo"] == "imagem":
            img = pasta_img / cena["arquivo"]
            medidas = rodar(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                             "stream=width,height", "-of", "csv=p=0", img], oque=f"ler {img.name}")
            w, h = (int(x) for x in medidas.strip().split("\n")[0].split(",")[:2])
            entradas += ["-i", img]
            extra = img.read_bytes()
            grafo, ultimo = d.imagem(cena, w / h), d.imagem(cena, w / h, so_ultimo=True)
        else:
            grafo, ultimo = d.cartao(cena), d.cartao(cena, so_ultimo=True)
        ultimo_do_bloco = num + 1 == len(cenas) or cenas[num + 1]["corte"]
        if cena["corte"]:
            grafo += f";[base]fade=in:0:{k}"
        else:  # funde com o último quadro da cena anterior
            entradas += ["-i", f"{anterior}.mkv"]
            grafo += (f";[{len(entradas) // 2 - 1}:v]loop={k}:1,setpts=N/({fps}*TB),format=yuva420p,"
                      f"fade=out:0:{k}:alpha=1[ant];[base][ant]overlay=eof_action=pass")
        if ultimo_do_bloco:
            grafo += f",fade=out:{n - k}:{k}"
        grafo += "".join("," + x for x in d.legendas(cena, legendas)) + ",format=yuv420p[saida]"

        chave = hashlib.sha256(json.dumps([VERSAO, grafo, d.textos, anterior, n]).encode()
                               + hashlib.sha256(extra).digest()
                               + hashlib.sha256(dados_fonte).digest()).hexdigest()[:16]
        nome = cena.get("arquivo") or cena["titulo"]
        if (partes / f"{chave}.mp4").is_file():
            print(f"  {num + 1}/{len(cenas)} {nome}: reaproveitada")
        else:
            print(f"  {num + 1}/{len(cenas)} {nome}: {n / fps:.1f} s...", flush=True)
            for arq, linha in d.textos.items():
                (partes / arq).write_text(linha, encoding="utf-8")
            onde = f"a cena {num + 1} ({nome})"
            # poucas tarefas simultâneas: um pouco mais lento, com bem menos memória
            base = ["ffmpeg", "-nostdin", "-y", "-v", "error", "-filter_complex_threads", "1"]
            if not ultimo_do_bloco:
                # último quadro, sem legenda, para fundir com a próxima cena. Tirá-lo do mesmo
                # comando do vídeo faria o FFmpeg guardar a cena inteira na memória
                rodar([*base, *entradas[:2 if extra else 0], "-filter_complex", ultimo, "-map", "[base]",
                       "-frames:v", "1", "-c:v", "ffv1", f"{chave}.mkv"], pasta=partes, oque=onde)
            rodar([*base, *entradas, "-filter_complex", grafo,
                   "-map", "[saida]", "-frames:v", n, "-r", fps, "-c:v", "libx264",
                   "-preset", "veryfast", "-crf", "20", "-threads", "2", "-pix_fmt", "yuv420p",
                   "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709",
                   "-video_track_timescale", "90000", "-f", "mp4", "nova.parcial"],
                  pasta=partes, oque=onde)
            (partes / "nova.parcial").replace(partes / f"{chave}.mp4")
        prontos.append(f"{chave}.mp4")
        anterior = chave
    return prontos


# ---------- som e arquivo final ----------

def juntar(prontos, partes, narracao, trilha, total, saida, abertura=ABERTURA):
    (partes / "lista.txt").write_text("".join(f"file '{p}'\n" for p in prontos), encoding="utf-8")
    cmd = ["ffmpeg", "-nostdin", "-y", "-v", "error", "-f", "concat", "-safe", "0",
           "-i", partes / "lista.txt", "-i", narracao]
    estereo = "aresample=48000,aformat=channel_layouts=stereo"
    grafo = f"[1:a]{estereo},adelay={round(abertura * 1000)}:all=1,apad,atrim=0:{total:.3f}"
    if trilha:
        cmd += ["-stream_loop", "-1", "-i", trilha]
        # a trilha é nivelada baixa e abaixa ainda mais enquanto há voz
        grafo += (f",asplit[voz][guia];[2:a]loudnorm=I=-28:TP=-6,{estereo},atrim=0:{total:.3f},"
                  f"afade=in:d=2,afade=out:st={max(0, total - 4):.3f}:d=4[musica];"
                  "[musica][guia]sidechaincompress=threshold=0.03:ratio=6:attack=50:release=700[baixa];"
                  "[voz][baixa]amix=inputs=2:duration=first:normalize=0")
    grafo += ",loudnorm=I=-16:TP=-1.5,aresample=48000[som]"
    saida.parent.mkdir(parents=True, exist_ok=True)
    parcial = saida.with_name(saida.name + ".parcial")
    rodar([*cmd, "-filter_complex", grafo, "-map", "0:v", "-map", "[som]", "-c:v", "copy",
           "-c:a", "aac", "-b:a", "192k", "-t", f"{total:.3f}", "-movflags", "+faststart",
           "-f", "mp4", parcial], oque="a junção final")
    return parcial


def conferir_video(arquivo, largura, altura, total):
    """Confere o MP4 antes de entregar: imagem, som, tamanho e duração."""
    dados = json.loads(rodar(["ffprobe", "-v", "error", "-show_streams", "-show_format",
                              "-of", "json", arquivo], oque="a conferência do vídeo"))
    tipos = {s["codec_type"]: s for s in dados["streams"]}
    if set(tipos) != {"video", "audio"}:
        raise Erro("o vídeo final ficou sem imagem ou sem som")
    if (tipos["video"]["width"], tipos["video"]["height"]) != (largura, altura):
        raise Erro("o vídeo final saiu com tamanho errado")
    for tipo, s in tipos.items():
        if abs(float(s["duration"]) - total) > 0.15:
            raise Erro(f"duração errada em {tipo}: {s['duration']} s, esperado {total:.2f} s")


def impressao(arquivo):
    return hashlib.sha256(arquivo.read_bytes()).hexdigest()


# ---------- comando ----------

def main(argv=None):
    ap = argparse.ArgumentParser(description="Monta o vídeo de um episódio.")
    ap.add_argument("episodio", nargs="?", help="por exemplo: ep001-kodak")
    ap.add_argument("--teste", action="store_true", help="usa docs/roteiro-exemplo.md")
    modo = ap.add_mutually_exclusive_group()
    modo.add_argument("--conferir", action="store_true", help="lista as cenas; não renderiza")
    modo.add_argument("--aprovar", action="store_true", help="registra a aprovação da prévia")
    modo.add_argument("--completo", action="store_true", help="vídeo inteiro; exige a aprovação")
    ap.add_argument("--altura", type=int, choices=[720, 1080], help="padrão: config/producao.json")
    ap.add_argument("--trilha", type=Path, help="música registrada em music/licencas.csv")
    ap.add_argument("--sem-legendas", action="store_true", help="não grava as legendas na imagem")
    args = ap.parse_args(argv)
    if bool(args.episodio) == args.teste:
        ap.error("informe um episódio ou use --teste")
    if args.teste and (args.aprovar or args.completo):
        ap.error("--teste não usa --aprovar nem --completo")

    marca = json.loads((RAIZ / "config/marca.json").read_text(encoding="utf-8"))
    config = json.loads((RAIZ / "config/producao.json").read_text(encoding="utf-8"))
    ep = args.episodio
    if args.teste:
        roteiro = RAIZ / "docs/roteiro-exemplo.md"
        pasta_voz = pasta_img = RAIZ / "previews/teste-voz"
        partes, saida = pasta_voz / ".partes", pasta_voz / "teste-video.mp4"
    else:
        if not re.fullmatch(r"ep\d{3}-[a-z0-9-]+", ep):
            raise Erro(f"nome de episódio fora do padrão ep001-tema: {ep}")
        roteiro = RAIZ / "scripts" / ep / "roteiro.md"
        pasta_voz, pasta_img = RAIZ / "narration" / ep, RAIZ / "assets" / ep
        partes = RAIZ / "renders" / ep / ".partes"
        previa, aprovacao = RAIZ / "previews" / ep / "previa.mp4", RAIZ / "reports" / f"aprovacao-{ep}.json"
        saida = RAIZ / "renders" / ep / f"{ep}.mp4" if args.completo else previa

        registro = previa.with_suffix(".json")

    def conferir_previa():
        """A prévia precisa ter sido feita com o roteiro e a voz de agora."""
        capitulos = narrar.ler_roteiro(roteiro)
        atual = [narrar.nome_do_capitulo(t, x, config["voz"]) for t, x in capitulos]
        try:
            usada = json.loads(registro.read_text(encoding="utf-8"))["narracao"]
        except FileNotFoundError:
            usada = None
        if usada != atual:
            raise Erro("a prévia é de uma versão antiga do roteiro ou da voz; gere outra e assista")

    if args.aprovar:
        if not previa.is_file():
            raise Erro("ainda não há prévia para aprovar")
        conferir_previa()
        aprovacao.parent.mkdir(parents=True, exist_ok=True)
        aprovacao.write_text(json.dumps({"episodio": ep, "data": datetime.now().isoformat("T", "seconds"),
                                         "previa_sha256": impressao(previa)}, indent=2) + "\n",
                             encoding="utf-8")
        print(f"Aprovação registrada: {aprovacao.relative_to(RAIZ)}")
        return 0
    if args.completo and config["exige_aprovacao_antes_do_render_final"]:
        try:
            aprovada = json.loads(aprovacao.read_text(encoding="utf-8"))["previa_sha256"]
        except FileNotFoundError:
            raise Erro("o vídeo completo só sai depois da aprovação: gere a prévia, assista "
                       "e rode com --aprovar") from None
        if not previa.is_file() or impressao(previa) != aprovada:
            raise Erro("a prévia mudou depois da aprovação; assista à atual e rode com --aprovar")
        conferir_previa()

    cenas, legendas, fim = planejar(roteiro, pasta_voz, config["voz"])
    if args.teste:
        partes.mkdir(parents=True, exist_ok=True)
        if not (pasta_img / "exemplo.png").is_file():  # imagem própria, só para ver o movimento
            rodar(["ffmpeg", "-nostdin", "-v", "error", "-f", "lavfi", "-i",
                   f"color=c={marca['cores']['preto_secundario'].replace('#', '0x')}:s=1600x900,"
                   f"format=rgb24,drawgrid=w=100:h=100:t=2:c={marca['cores']['dourado'].replace('#', '0x')}",
                   "-frames:v", "1", pasta_img / "exemplo.png"])
    faltam = sorted({c["arquivo"] for c in cenas if c["tipo"] == "imagem"
                     and not (pasta_img / c["arquivo"]).is_file()})
    if faltam:
        raise Erro("imagens citadas no roteiro que não existem: " + ", ".join(faltam))
    erros = []
    if not args.teste:
        verificar_licencas(RAIZ, f"assets/{ep}", erros)
        if any(".." in Path(c.get("arquivo", "")).parts or Path(c.get("arquivo", "")).is_absolute()
               for c in cenas):
            erros.append(f"as imagens do roteiro devem ficar em assets/{ep}/")
    if args.trilha:
        if not args.trilha.is_file():
            raise Erro(f"trilha não encontrada: {args.trilha}")
        if (RAIZ / "music").resolve() not in args.trilha.resolve().parents:
            erros.append("a trilha deve ficar em music/")
        verificar_licencas(RAIZ, "music", erros)
    if erros:
        raise Erro("material sem licença em ordem:\n" + "\n".join(erros))

    cenas, total = com_marca(cenas, fim, marca)
    fps = config["video"]["fps"]
    em_quadros(cenas, total, fps)
    print(f"{len(cenas)} cenas, {minutos(total)}")
    for c in cenas:
        if c["quadros"] > CENA_LONGA * fps:
            print(f"[AVISO] cena parada por {c['quadros'] / fps:.0f} s: {c.get('arquivo') or c['titulo']}")
    if args.conferir:
        for c in cenas:
            t = c["inicio"]
            print(f"  {int(t // 60):02}:{t % 60:04.1f}  {c['quadros'] / fps:5.1f} s  "
                  f"{c.get('arquivo') or 'cartão: ' + c['titulo']}")
        return 0

    if not (args.teste or args.completo) and total > PREVIA:
        total = PREVIA
        cenas = [c for c in cenas if c["inicio"] <= total - CENA_MINIMA]
        cenas[-1]["quadros"] = round(total * fps) - cenas[-1]["quadro"]
        print(f"Prévia: primeiros {minutos(total)}")
    if not args.teste:
        conferir_imagens(cenas, pasta_img)
    altura = args.altura or config["video"]["altura"]
    largura = altura * 16 // 9
    prontos = renderizar(cenas, [] if args.sem_legendas else estender(legendas), pasta_img, partes,
                         largura, altura, fps, marca["cores"])
    print("  Juntando imagem e som...", flush=True)
    parcial = juntar(prontos, partes, pasta_voz / "narracao.wav",
                     args.trilha and args.trilha.resolve(), total, saida)
    conferir_video(parcial, largura, altura, total)
    parcial.replace(saida)
    if not (args.teste or args.completo):
        nomes = [narrar.nome_do_capitulo(t, x, config["voz"]) for t, x in narrar.ler_roteiro(roteiro)]
        narrar.gravar(registro, (json.dumps({"narracao": nomes}, indent=2) + "\n").encode())
    print(f"Vídeo pronto: {saida.relative_to(RAIZ)} ({largura}x{altura}, {minutos(total)})")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Erro as e:
        print(f"[ERRO] {e}", file=sys.stderr)
        sys.exit(1)
    except KeyboardInterrupt:
        print("\nInterrompido. As cenas prontas foram mantidas.", file=sys.stderr)
        sys.exit(130)
