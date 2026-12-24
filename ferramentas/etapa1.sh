#!/usr/bin/env bash
# ARQUIVO DOS IMPERIOS - Etapa 1: inspecao do ambiente e estrutura inicial.
# Nao instala nada, nao apaga e nao sobrescreve arquivos existentes.
# So escreve dentro da pasta do projeto. Uso: bash ferramentas/etapa1.sh (repetir e seguro)
set -u
BASE="$HOME/NEXORBIN"
RAIZ="$BASE/arquivo-dos-imperios"
# rodando de dentro do repositorio clonado, usa a propria pasta do repositorio
AQUI="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
if [ -f "$AQUI/config/marca.json" ] && [ -f "$AQUI/AGENTS.md" ]; then RAIZ="$AQUI"; fi
EP="ep001-kodak"
VOZ="pt-BR-AntonioNeural"
PASTAS="research scripts narration assets music subtitles thumbnails previews renders shorts logs reports"
FALHAS=0; AVISOS=0

BASE_EXISTIA=sim; [ -d "$BASE" ] || BASE_EXISTIA=nao
mkdir -p "$RAIZ/config" || { echo "ERRO: nao consegui criar $RAIZ"; exit 1; }
for p in $PASTAS; do
  mkdir -p "$RAIZ/$p" || exit 1
  # cada episodio tem sua pasta de trabalho; musica, logs e relatorios sao comuns
  case $p in logs|reports|music) ;; *) mkdir -p "$RAIZ/$p/$EP" || exit 1 ;; esac
done

ID="$(date +%Y%m%d-%H%M%S)-$$"
REL="$RAIZ/reports/etapa1-$ID.md"
LOG="$RAIZ/logs/etapa1-$ID.log"
TV="$RAIZ/logs/teste-$ID.mp4"
TA="$RAIZ/logs/teste-$ID.mp3"
trap 'rm -f "$TV" "$TA"' EXIT   # so os dois temporarios criados aqui

diz(){ echo "$*" | tee -a "$REL"; }
ok(){ diz "- [OK] $*"; }
aviso(){ diz "- [AVISO] $*"; AVISOS=$((AVISOS+1)); }
falha(){ diz "- [FALTA] $*"; FALHAS=$((FALHAS+1)); }
# cria o arquivo com o texto da entrada, so se ainda nao existir
novo(){
  if [ -e "$1" ]; then cat >/dev/null; ok "mantido: ${1#"$RAIZ"/}"
  elif cat >"$1"; then ok "criado: ${1#"$RAIZ"/}"
  else falha "nao consegui criar ${1#"$RAIZ"/}"; fi
}

diz "# Relatorio da Etapa 1 - Arquivo dos Imperios"
diz ""
diz "## Sistema"
diz "- Data: $(date '+%Y-%m-%d %H:%M')"
diz "- Maquina: $(uname -m), $(nproc 2>/dev/null || echo '?') nucleos, Termux: ${TERMUX_VERSION:-nao detectado}"
diz "- Memoria: $(LC_ALL=C awk '/MemTotal/{t=$2}/MemAvailable/{a=$2}END{printf "%.1f GB total, %.1f GB livre",t/1048576,a/1048576}' /proc/meminfo 2>/dev/null)"
LIVRE=$(df -Pk "$RAIZ" 2>/dev/null | awk 'NR==2{print int($4/1048576)}')
if [ "${LIVRE:-0}" -ge 5 ]; then ok "espaco livre: ${LIVRE} GB"
else aviso "espaco livre: ${LIVRE:-?} GB (recomendo 5 GB ou mais)"; fi
diz "- Pasta NEXORBIN ja existia: $BASE_EXISTIA"

diz ""
diz "## Ferramentas"
for c in python3 node ffmpeg ffprobe edge-tts; do
  if command -v "$c" >/dev/null 2>&1; then
    case $c in
      ff*) v=$("$c" -version 2>/dev/null | head -n 1 | cut -d' ' -f1-3) ;;
      *) v=$("$c" --version 2>&1 | head -n 1) ;;
    esac
    ok "$c: $v"
  else falha "$c nao encontrado"; fi
done
for m in PIL numpy; do
  if v=$(python3 -c "import $m;print($m.__version__)" 2>/dev/null); then ok "Python $m: $v"
  else aviso "Python $m ausente (usado para thumbnails e graficos)"; fi
done

diz ""
diz "## Recursos do FFmpeg"
if command -v ffmpeg >/dev/null 2>&1; then
  ENC=$(ffmpeg -hide_banner -encoders 2>/dev/null)
  FIL=$(ffmpeg -hide_banner -filters 2>/dev/null)
  for e in libx264 aac; do
    if grep -qw "$e" <<<"$ENC"; then ok "codificador $e"; else falha "codificador $e"; fi
  done
  for f in zoompan xfade subtitles drawtext loudnorm sidechaincompress; do
    if grep -qw "$f" <<<"$FIL"; then ok "filtro $f"; else aviso "filtro $f ausente"; fi
  done
  T0=$(date +%s)
  if ffmpeg -nostdin -y -v error -f lavfi -i "testsrc2=s=1920x1080:r=30:d=10" \
     -vf "zoompan=z='1+0.0005*on':d=1:s=1920x1080:fps=30,format=yuv420p" \
     -c:v libx264 -preset veryfast -crf 21 "$TV" 2>>"$LOG"; then
    SEG=$(( $(date +%s)-T0 )); [ "$SEG" -lt 1 ] && SEG=1
    ok "teste 1080p: 10 s de video renderizados em cerca de $SEG s"
    diz "- Estimativa para 12 min: cerca de $(( SEG*72/60 )) min (aproximada; legendas e transicoes aumentam)"
  else falha "teste de renderizacao 1080p (detalhes em logs/)"; fi
fi

diz ""
diz "## Narracao ($VOZ)"
AMOSTRA="$RAIZ/previews/$EP/amostra-voz.mp3"
if [ -s "$AMOSTRA" ]; then ok "amostra ja existia, mantida"
elif command -v edge-tts >/dev/null 2>&1; then
  if edge-tts --voice "$VOZ" --rate=-8% --pitch=-6Hz \
     --text "Todo império tem uma história. Nem todas foram contadas. Este é o Arquivo dos Impérios." \
     --write-media "$TA" >>"$LOG" 2>&1 && [ -s "$TA" ]; then
    cp "$TA" "$AMOSTRA" && ok "amostra criada: previews/$EP/amostra-voz.mp3"
  else falha "edge-tts nao gerou audio (internet? detalhes em logs/)"; fi
else falha "sem edge-tts, amostra nao gerada"; fi

diz ""
diz "## Arquivos do projeto"
novo "$RAIZ/config/marca.json" <<'J'
{
  "nome": "ARQUIVO DOS IMPÉRIOS",
  "assinatura": "DINHEIRO • PODER • NEGÓCIOS • HISTÓRIA",
  "slogan": "Todo império tem uma história. Nem todas foram contadas.",
  "selo": "PRODUÇÃO DOCUMENTAL",
  "cores": {
    "fundo": "#0B1118",
    "preto_secundario": "#14191F",
    "dourado": "#C6A15B",
    "branco": "#F1EBDD",
    "cinza": "#A6ADB5"
  }
}
J
novo "$RAIZ/config/producao.json" <<'J'
{
  "video": {"largura": 1920, "altura": 1080, "fps": 30},
  "thumbnail": {"largura": 1280, "altura": 720},
  "duracao_min": [10, 15],
  "roteiro_palavras": [1500, 2200],
  "voz": {"motor": "edge-tts", "nome": "pt-BR-AntonioNeural", "rate": "-8%", "pitch": "-6Hz"},
  "apis_pagas": false,
  "exige_aprovacao_antes_do_render_final": true,
  "publicacao_automatica": false
}
J
novo "$RAIZ/research/$EP/fontes.csv" <<'J'
id,afirmacao,fonte,link,data_consulta,segunda_fonte,situacao
J
novo "$RAIZ/assets/$EP/licencas.csv" <<'J'
arquivo,titulo,autor,origem,link,licenca,credito_exigido,data_consulta
J
novo "$RAIZ/README.md" <<'J'
# Arquivo dos Impérios

Produtora documental independente. Sem APIs pagas. Nada é publicado sem aprovação.

- `config/`: marca e parâmetros de produção
- Cada episódio tem uma subpasta com o mesmo nome (ex.: `ep001-kodak`) em `research/`,
  `scripts/`, `narration/`, `assets/`, `subtitles/`, `thumbnails/`, `previews/`,
  `renders/` e `shorts/`
- `music/`, `logs/` e `reports/` são comuns a todos os episódios
- `fontes.csv` registra cada fato; `licencas.csv` registra cada imagem
J
if command -v python3 >/dev/null 2>&1; then
  for j in marca producao; do
    if python3 -m json.tool "$RAIZ/config/$j.json" >/dev/null 2>&1; then ok "$j.json valido"
    else falha "$j.json invalido"; fi
  done
fi

diz ""
diz "## Resultado"
diz "- Itens faltando: $FALHAS | Avisos: $AVISOS"
diz "- Projeto: $RAIZ"
echo
echo "Relatorio salvo em: $REL"
[ "$FALHAS" -eq 0 ]
