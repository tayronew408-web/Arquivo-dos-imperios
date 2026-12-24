#!/usr/bin/env python3
"""Confere a estrutura do projeto. Uso: python3 ferramentas/verificar.py [--sem-midia]

Só usa a biblioteca padrão. Não altera nada. Sai com 1 se houver problema.

--sem-midia: não cobra a presença dos arquivos citados em licencas.csv. É o modo
dos testes no GitHub, onde imagens e áudios não ficam guardados (ver .gitignore).
"""
import argparse
import csv
import json
import os
import posixpath
import re
import subprocess
import sys
from datetime import date
from pathlib import Path
from urllib.parse import urlsplit

POR_EPISODIO = ["research", "scripts", "narration", "assets", "subtitles",
                "thumbnails", "previews", "renders", "shorts"]
COMUNS = ["config", "music", "logs", "reports"]
CORES = {"fundo", "preto_secundario", "dourado", "branco", "cinza"}
FONTES = ["id", "afirmacao", "fonte", "link", "data_consulta", "segunda_fonte", "situacao"]
OBRIGATORIOS_FONTE = ["id", "afirmacao", "fonte", "link", "data_consulta"]
LICENCAS = ["arquivo", "titulo", "autor", "origem", "link", "licenca",
            "credito_exigido", "data_consulta"]
OBRIGATORIOS_LICENCA = ["arquivo", "origem", "link", "licenca", "data_consulta"]
# respostas que não identificam de onde o material veio nem o que ele permite
VAGOS = {"?", "-", "--", "n/a", "na", "nd", "n/d", "nenhum", "nenhuma", "desconhecido",
         "desconhecida", "não sei", "nao sei", "não informado", "não informada",
         "nao informado", "nao informada", "a verificar", "a definir", "pendente",
         "internet", "web", "google", "google imagens", "google images", "pinterest"}
LIMITE_MB = 10


def ler_json(caminho, erros):
    try:
        dados = json.loads(caminho.read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        erros.append(f"{caminho.name}: {e}")
        return {}
    if not isinstance(dados, dict):
        erros.append(f"{caminho.name}: deveria ser um objeto JSON")
        return {}
    return dados


def ler_csv(caminho, nome, colunas, erros):
    """Devolve [(número da linha, {coluna: texto})]; os problemas vão para erros."""
    if not caminho.is_file():
        erros.append(f"arquivo ausente: {nome}")
        return []
    try:
        # utf-8-sig: planilhas de celular costumam gravar uma marca no início do arquivo
        with caminho.open(encoding="utf-8-sig", newline="") as f:
            leitor = csv.DictReader(f)
            linhas = [(leitor.line_num, linha) for linha in leitor]
    except (OSError, ValueError, csv.Error) as e:
        erros.append(f"{nome}: {e}")
        return []
    if leitor.fieldnames != colunas:
        erros.append(f"{nome}: a primeira linha deveria ser {','.join(colunas)}")
        return []
    certas = []
    for n, linha in linhas:
        if None in linha:
            erros.append(f"{nome} linha {n}: colunas demais (texto com vírgula precisa de aspas)")
            continue
        certas.append((n, {c: (linha[c] or "").strip() for c in colunas}))
    return certas


def data_valida(texto):
    try:
        return bool(re.fullmatch(r"\d{4}-\d{2}-\d{2}", texto, re.ASCII)) \
            and bool(date.fromisoformat(texto))
    except ValueError:
        return False


def link_valido(texto):
    try:
        partes = urlsplit(texto)
        return partes.scheme in ("http", "https") and "." in (partes.hostname or "") \
            and not re.search(r"\s", texto)
    except ValueError:
        return False


def conferir_campos(onde, linha, obrigatorios, erros):
    for c in obrigatorios:
        if not linha[c]:
            erros.append(f"{onde}: falta {c}")
    if linha["link"] and not link_valido(linha["link"]):
        erros.append(f"{onde}: link inválido: {linha['link']}")
    if linha["data_consulta"] and not data_valida(linha["data_consulta"]):
        erros.append(f"{onde}: data_consulta deveria ser AAAA-MM-DD: {linha['data_consulta']}")


def verificar_fontes(raiz, ep, erros):
    nome = f"research/{ep}/fontes.csv"
    antes = len(erros)
    linhas = ler_csv(raiz / nome, nome, FONTES, erros)
    vistos = {}
    for n, linha in linhas:
        onde = f"{nome} linha {n}"
        conferir_campos(onde, linha, OBRIGATORIOS_FONTE, erros)
        if linha["id"] in vistos:
            erros.append(f"{onde}: id repetido: {linha['id']} (já usado na linha {vistos[linha['id']]})")
        elif linha["id"]:
            vistos[linha["id"]] = n
    roteiro = any(a.is_file() and not a.name.startswith(".")
                  for a in (raiz / "scripts" / ep).rglob("*"))
    if roteiro and not linhas and len(erros) == antes:
        erros.append(f"{nome}: o episódio já tem roteiro, mas nenhuma fonte cadastrada")


def verificar_licencas(raiz, onde_fica, erros, midia=True):
    """onde_fica: pasta com o material e o licencas.csv, como assets/ep001-kodak ou music."""
    nome = f"{onde_fica}/licencas.csv"
    pasta = raiz / onde_fica
    vistos = {}
    for n, linha in ler_csv(raiz / nome, nome, LICENCAS, erros):
        onde = f"{nome} linha {n}"
        conferir_campos(onde, linha, OBRIGATORIOS_LICENCA, erros)
        for c in ("origem", "licenca"):
            if linha[c].casefold().rstrip(".") in VAGOS:
                erros.append(f"{onde}: {c} não identificável: {linha[c]}")
        if not linha["arquivo"]:
            continue
        arquivo = posixpath.normpath(linha["arquivo"])
        if arquivo.startswith(("/", "../")) or arquivo in (".", ".."):
            erros.append(f"{onde}: arquivo deve ficar dentro de {onde_fica}/: {linha['arquivo']}")
            continue
        if arquivo in vistos:
            erros.append(f"{onde}: arquivo repetido: {arquivo} (já registrado na linha {vistos[arquivo]})")
            continue
        vistos[arquivo] = n
        if midia and not (pasta / arquivo).is_file():
            erros.append(f"{onde}: arquivo registrado não existe: {arquivo}")
    for arq in sorted(pasta.rglob("*")):
        rel = arq.relative_to(pasta).as_posix()
        if arq.is_file() and not arq.name.startswith(".") and rel != "licencas.csv" \
                and rel not in vistos:
            erros.append(f"{onde_fica}: material sem licença registrada: {rel}")


def verificar_config(raiz, erros):
    marca = ler_json(raiz / "config/marca.json", erros)
    cores = marca.get("cores", {})
    if not isinstance(cores, dict) or set(cores) != CORES:
        erros.append("marca.json: a paleta precisa das 5 cores oficiais")
    else:
        for nome, cor in cores.items():
            if not re.fullmatch(r"#[0-9A-Fa-f]{6}", str(cor)):
                erros.append(f"marca.json: cor inválida em {nome}: {cor}")

    prod = ler_json(raiz / "config/producao.json", erros)
    for chave, valor in {"apis_pagas": False, "publicacao_automatica": False,
                         "exige_aprovacao_antes_do_render_final": True}.items():
        if prod.get(chave) is not valor:
            erros.append(f"producao.json: {chave} deve ser {str(valor).lower()} (regra do projeto)")


def verificar(raiz, midia=True):
    raiz = Path(raiz)
    erros = []
    for p in COMUNS + POR_EPISODIO:
        if not (raiz / p).is_dir():
            erros.append(f"pasta ausente: {p}/")
    verificar_config(raiz, erros)

    # a trilha é opcional, mas toda música precisa de licença registrada
    if any(not a.name.startswith(".") for a in (raiz / "music").glob("*")):
        verificar_licencas(raiz, "music", erros, midia)

    episodios = sorted({d.name for p in POR_EPISODIO for d in (raiz / p).glob("ep*") if d.is_dir()})
    if not episodios:
        erros.append("nenhum episódio encontrado: crie ao menos um, como ep001-kodak, em "
                     + ", ".join(f"{p}/" for p in POR_EPISODIO))
    for ep in episodios:
        if not re.fullmatch(r"ep\d{3}-[a-z0-9-]+", ep):
            erros.append(f"nome de episódio fora do padrão ep001-tema: {ep}")
        for p in POR_EPISODIO:
            if (raiz / p).is_dir() and not (raiz / p / ep).is_dir():
                erros.append(f"pasta ausente: {p}/{ep}/")
        verificar_fontes(raiz, ep, erros)
        verificar_licencas(raiz, f"assets/{ep}", erros, midia)
    return erros


def grandes_no_git(raiz):
    """Arquivos grandes que iriam para o GitHub: rastreados ou novos, fora do .gitignore.

    Devolve (erros, avisos)."""
    raiz = Path(raiz)
    try:
        r = subprocess.run(["git", "-C", str(raiz), "ls-files", "-z", "--cached", "--others",
                            "--exclude-standard"], capture_output=True)
    except OSError:
        return [], ["git não encontrado: tamanho dos arquivos não conferido"]
    if r.returncode:
        motivo = os.fsdecode(r.stderr).strip().splitlines()
        return [], ["tamanho dos arquivos não conferido pelo git: "
                    + (motivo[0] if motivo else f"código {r.returncode}")]
    erros = []
    for nome in sorted(set(os.fsdecode(r.stdout).split("\0")) - {""}):
        arq = raiz / nome
        if arq.is_file() and arq.stat().st_size > LIMITE_MB * 1048576:
            erros.append(f"arquivo grande demais para o GitHub (limite do projeto: {LIMITE_MB} MB): {nome}")
    return erros, []


def main():
    ap = argparse.ArgumentParser(description="Confere a estrutura do projeto.")
    ap.add_argument("--sem-midia", action="store_true",
                    help="não cobra a presença dos arquivos citados em licencas.csv")
    args = ap.parse_args()
    raiz = Path(__file__).resolve().parent.parent
    grandes, avisos = grandes_no_git(raiz)
    erros = verificar(raiz, midia=not args.sem_midia) + grandes
    for a in avisos:
        print(f"[AVISO] {a}")
    for e in erros:
        print(f"[ERRO] {e}")
    print(f"Projeto com {len(erros)} problema(s)." if erros else "Projeto OK.")
    return 1 if erros else 0


if __name__ == "__main__":
    sys.exit(main())
