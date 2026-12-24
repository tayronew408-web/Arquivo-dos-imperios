#!/usr/bin/env bash
# ARQUIVO DOS IMPERIOS - Etapa 1: inspecao do ambiente e estrutura inicial.
# Nao instala nada, nao apaga e nao sobrescreve arquivos existentes.
# So escreve dentro da pasta do projeto. Repetir e seguro.
set -u
ajuda(){
  echo "Uso: bash etapa1.sh [--com-720p]"
  echo "  --com-720p  testa a renderizacao em 720p antes; se falhar, pula o teste pesado em 1080p"
  echo "  --ajuda     mostra esta mensagem"
}
COM720=nao
for a in "$@"; do
  case $a in
    --com-720p) COM720=sim ;;
    --ajuda|-h|--help) ajuda; exit 0 ;;
    *) echo "ERRO: opcao desconhecida: $a" >&2; ajuda >&2; exit 2 ;;
  esac
done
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
FFMPEG_ABRE=nao
for c in python3 node ffmpeg ffprobe edge-tts; do
  if ! command -v "$c" >/dev/null 2>&1; then falha "$c nao encontrado"; continue; fi
  case $c in ff*) op=-version ;; *) op=--version ;; esac
  if v=$("$c" "$op" 2>&1); then
    v=$(head -n 1 <<<"$v")
    case $c in ff*) v=$(cut -d' ' -f1-3 <<<"$v") ;; esac
    ok "$c: $v"
    [ "$c" = ffmpeg ] && FFMPEG_ABRE=sim
  else
    falha "$c esta instalado, mas nao abre: $(tail -n 1 <<<"$v")"
    { echo "== $c $op"; echo "$v"; } >>"$LOG"
  fi
done
for m in PIL numpy; do
  if v=$(python3 -c "import $m;print($m.__version__)" 2>/dev/null); then ok "Python $m: $v"
  else aviso "Python $m ausente (usado para thumbnails e graficos)"; fi
done

diz ""
diz "## Recursos do FFmpeg"
# explica em portugues a causa provavel; $1 = codigo de saida, $2 = mensagens do ffmpeg
causa(){
  case $2 in
    *"Unknown encoder"*|*"ncoder not found"*) echo "o FFmpeg instalado nao tem o codificador de video pedido" ;;
    *"No such filter"*|*"ilter not found"*) echo "o FFmpeg instalado nao tem um dos filtros pedidos" ;;
    *"No space left"*) echo "acabou o espaco livre no celular" ;;
    *"annot allocate memory"*|*"malloc"*) echo "faltou memoria; feche outros aplicativos e tente de novo" ;;
    *"CANNOT LINK"*|*"shared librar"*) echo "uma biblioteca usada pelo FFmpeg esta ausente ou em versao incompativel" ;;
    *"ermission denied"*) echo "sem permissao para gravar na pasta do projeto" ;;
    *) if [ "$1" -eq 137 ]; then echo "o sistema encerrou o FFmpeg, em geral por falta de memoria ou limite do Android"
       else echo "causa nao identificada"; fi ;;
  esac
}
# renderiza 10 s de teste; $1 = nome, $2 = tamanho. Deixa a duracao em SEG
renderizar(){
  local t0 msg rc
  t0=$(date +%s)
  msg=$(ffmpeg -nostdin -y -v error -f lavfi -i "testsrc2=s=$2:r=30:d=10" \
    -vf "zoompan=z='1+0.0005*on':d=1:s=$2:fps=30,format=yuv420p" \
    -c:v libx264 -preset veryfast -crf 21 "$TV" 2>&1)
  rc=$?
  SEG=$(( $(date +%s)-t0 )); [ "$SEG" -lt 1 ] && SEG=1
  if [ "$rc" -eq 0 ] && [ -s "$TV" ]; then
    ok "teste $1: 10 s de video renderizados em cerca de $SEG s"; return 0
  fi
  { echo "== teste $1 (codigo $rc)"; echo "$msg"; } >>"$LOG"
  falha "teste de renderizacao $1 (codigo $rc): $(causa "$rc" "$msg")"
  if [ -n "$msg" ]; then diz "  - Mensagem do FFmpeg: $(tail -n 1 <<<"$msg" | cut -c1-300)"; fi
  diz "  - Detalhes: logs/${LOG##*/}"
  return 1
}
# lista os nomes disponiveis (segunda coluna); $1 = -encoders ou -filters
nomes(){
  local saida
  if saida=$(ffmpeg -hide_banner "$1" 2>>"$LOG"); then awk '{print $2}' <<<"$saida"; else return 1; fi
}
if [ "$FFMPEG_ABRE" = sim ]; then
  AUSENTES=""
  if ENC=$(nomes -encoders); then
    for e in "libx264:video H.264" "aac:audio AAC"; do
      if grep -qx "${e%%:*}" <<<"$ENC"; then ok "codificador ${e%%:*}"
      else falha "codificador ${e%%:*} ausente (${e#*:})"; AUSENTES="$AUSENTES ${e%%:*}"; fi
    done
  else falha "o FFmpeg nao conseguiu listar os codificadores (detalhes em logs/${LOG##*/})"; fi
  if FIL=$(nomes -filters); then
    for f in "zoompan:movimento de camera" "xfade:transicoes" "subtitles:legendas" \
             "drawtext:textos na tela" "loudnorm:volume uniforme" \
             "sidechaincompress:baixar a trilha durante a voz"; do
      if grep -qx "${f%%:*}" <<<"$FIL"; then ok "filtro ${f%%:*}"
      else aviso "filtro ${f%%:*} ausente (${f#*:})"; AUSENTES="$AUSENTES ${f%%:*}"; fi
    done
  else falha "o FFmpeg nao conseguiu listar os filtros (detalhes em logs/${LOG##*/})"; fi
  [ -z "$AUSENTES" ] || diz "- Ausentes no FFmpeg:$AUSENTES. Nada foi instalado; traga este relatorio para avaliar."

  if [ "$COM720" = sim ] && ! renderizar 720p 1280x720; then
    aviso "teste 1080p pulado, porque o de 720p falhou"
  elif renderizar 1080p 1920x1080; then
    diz "- Estimativa para 12 min: cerca de $(( SEG*72/60 )) min (aproximada; legendas e transicoes aumentam)"
  fi
else diz "- Testes pulados: o FFmpeg nao esta disponivel (veja Ferramentas)"; fi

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
  "voz": {"motor": "piper", "nome": "pt_BR-jeff-medium", "modelo": "narration/vozes/pt_BR-jeff-medium.onnx", "ritmo": 1.1, "pausa_frase": 0.45},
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
