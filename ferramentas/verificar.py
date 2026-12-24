#!/usr/bin/env python3
"""Confere a estrutura do projeto. Uso: python3 ferramentas/verificar.py

Só usa a biblioteca padrão. Não altera nada. Sai com 1 se houver problema.
"""
import csv
import json
import re
import subprocess
import sys
from pathlib import Path

POR_EPISODIO = ["research", "scripts", "narration", "assets", "subtitles",
                "thumbnails", "previews", "renders", "shorts"]
COMUNS = ["config", "music", "logs", "reports"]
CORES = {"fundo", "preto_secundario", "dourado", "branco", "cinza"}
FONTES = ["id", "afirmacao", "fonte", "link", "data_consulta", "segunda_fonte", "situacao"]
LICENCAS = ["arquivo", "titulo", "autor", "origem", "link", "licenca",
            "credito_exigido", "data_consulta"]
OBRIGATORIOS_LICENCA = ["arquivo", "origem", "link", "licenca"]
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


def ler_csv(caminho, colunas, erros):
    try:
        with caminho.open(encoding="utf-8", newline="") as f:
            leitor = csv.DictReader(f)
            linhas = list(leitor)
    except (OSError, ValueError) as e:
        erros.append(f"{caminho}: {e}")
        return []
    if leitor.fieldnames != colunas:
        erros.append(f"{caminho}: colunas deveriam ser {','.join(colunas)}")
        return []
    return linhas


def verificar(raiz):
    raiz = Path(raiz)
    erros = []
    for p in COMUNS + POR_EPISODIO:
        if not (raiz / p).is_dir():
            erros.append(f"pasta ausente: {p}/")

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

    episodios = {d.name for p in POR_EPISODIO for d in (raiz / p).glob("ep*") if d.is_dir()}
    for ep in sorted(episodios):
        if not re.fullmatch(r"ep\d{3}-[a-z0-9-]+", ep):
            erros.append(f"nome de episódio fora do padrão ep001-tema: {ep}")
        ler_csv(raiz / "research" / ep / "fontes.csv", FONTES, erros)
        licencas = raiz / "assets" / ep / "licencas.csv"
        registrados = set()
        for n, linha in enumerate(ler_csv(licencas, LICENCAS, erros), 2):
            registrados.add(linha["arquivo"])
            for c in OBRIGATORIOS_LICENCA:
                if not (linha[c] or "").strip():
                    erros.append(f"{ep}/licencas.csv linha {n}: falta {c}")
        for arq in sorted((raiz / "assets" / ep).rglob("*")):
            rel = arq.relative_to(raiz / "assets" / ep).as_posix()
            if arq.is_file() and not arq.name.startswith(".") and arq != licencas \
                    and rel not in registrados:
                erros.append(f"{ep}: material sem licença registrada: {rel}")
    return erros


def grandes_no_git(raiz):
    r = subprocess.run(["git", "-C", str(raiz), "ls-files", "-z"], capture_output=True, text=True)
    if r.returncode:
        return []  # fora de um repositório git não há o que conferir
    return [f"arquivo grande demais para o GitHub: {a}" for a in r.stdout.split("\0")
            if a and (Path(raiz) / a).is_file()
            and (Path(raiz) / a).stat().st_size > LIMITE_MB * 1048576]


def main():
    raiz = Path(__file__).resolve().parent.parent
    erros = verificar(raiz) + grandes_no_git(raiz)
    for e in erros:
        print(f"[ERRO] {e}")
    print("Projeto com problemas." if erros else "Projeto OK.")
    return 1 if erros else 0


if __name__ == "__main__":
    sys.exit(main())
