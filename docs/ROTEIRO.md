# Formato do roteiro

Cada episódio tem um arquivo `scripts/<episódio>/roteiro.md`, em texto simples:

```markdown
# Título do episódio

> Nota de produção: não é narrada.

## Nome do capítulo

Texto que será narrado.

<!-- cena: também não é narrado -->
```

- `## ` abre um capítulo. O nome dele não é lido em voz alta.
- Linhas com `>` e trechos entre `<!--` e `-->` não são narrados.
- Parágrafos são livres. Asteriscos são ignorados.
- Com o roteiro criado, `fontes.csv` precisa ter ao menos uma fonte.

## Gerar voz e legendas

Teste com o exemplo:

```bash
python3 ferramentas/narrar.py --teste
```

Conferir um episódio sem gerar nada:

```bash
python3 ferramentas/narrar.py ep001-kodak --conferir
```

Gerar:

```bash
python3 ferramentas/narrar.py ep001-kodak
```

Só os capítulos com texto ou voz alterados são gerados de novo. Para refazer um capítulo sem mudar o texto, use `--refazer` com o número dele.

## O que é criado

| Arquivo | Uso |
|---|---|
| `narration/<ep>/<capítulo>-<código>.mp3` e `.json` | Áudio do capítulo e tempo de cada palavra |
| `narration/<ep>/narracao.wav` | Narração completa, com pausas entre capítulos |
| `narration/<ep>/linha-do-tempo.json` | Início e fim de cada capítulo, para a montagem |
| `subtitles/<ep>/<ep>.srt` | Legendas sincronizadas |

O código no nome muda quando o texto ou a voz muda, então versões antigas dos capítulos ficam guardadas.

## Imagens e thumbnail

```bash
python3 ferramentas/baixar_imagens.py ep001-kodak
```

```bash
python3 ferramentas/capa.py ep001-kodak
```

O primeiro baixa as imagens registradas em `licencas.csv` e não toca nas que já existem. O segundo cria `thumbnails/ep001-kodak/capa.jpg` a partir de `capa.json`, na mesma pasta.

## Marcar as cenas

A cena entra quando a voz chega ao ponto em que ela foi escrita:

```markdown
## A câmera na caixa

<!-- imagem: fabrica-1890.jpg | aproximar -->
No fim do século, a fábrica não parava. <!-- cartao: 1888 | A primeira câmera Kodak --> Tudo mudou com uma câmera simples.
```

- **Imagem:** o arquivo fica em `assets/<ep>/` e precisa estar em `licencas.csv`.
- **Movimento:** `aproximar`, `afastar`, `esquerda`, `direita` ou `parado`. Sem indicar, o programa escolhe.
- **Enquadramento:** `inteira` mostra a foto toda, com fundo desfocado; `preencher` ocupa a tela. Fotos verticais usam `inteira` por padrão.
- **Cartão:** título e, depois de `|`, um texto curto.
- Marcar cenas não muda a narração, então não é preciso gerar a voz de novo.
- Capítulo sem cena no começo abre com um cartão com o nome dele.
- Coloque a marcação entre palavras, nunca colada a elas.

## Montar o vídeo

Teste com o exemplo, depois do `narrar.py --teste`:

```bash
python3 ferramentas/montar.py --teste --altura 720
```

| Comando | O que faz |
|---|---|
| `montar.py <ep> --conferir` | Lista cenas e tempos, sem renderizar |
| `montar.py <ep>` | Prévia dos primeiros 45 segundos |
| `montar.py <ep> --aprovar` | Registra a aprovação do dono; só ele deve usar |
| `montar.py <ep> --completo` | Vídeo inteiro, só depois da aprovação |

Opções: `--altura 720`, `--sem-legendas` e `--trilha music/arquivo.mp3`. Músicas precisam de registro em `music/licencas.csv`, com as mesmas colunas das imagens.

As cenas prontas ficam em `.partes/` e são reaproveitadas. Se faltar espaço, essa pasta pode ser apagada: ela é refeita quando necessário.

## Voz

A voz atual é **Jeff**, do Piper: gratuita e sem internet. O celular não precisa do Piper se os capítulos prontos estiverem em `narration/<ep>/`; o `narrar.py` só os junta.

Para gerar capítulos novos em um ambiente com o Piper (`pip install piper-tts onnx`):

1. Baixe `pt_BR-jeff-medium.onnx` e `pt_BR-jeff-medium.onnx.json` de [rhasspy/piper-voices](https://huggingface.co/rhasspy/piper-voices/tree/main/pt/pt_BR/jeff/medium) para `narration/vozes/`.
2. Prepare o modelo para informar os tempos das palavras:

```bash
python3 -m piper_tts.patch_voice_with_alignment narration/vozes/pt_BR-jeff-medium.onnx
```

A instalação do Piper no Termux ainda não foi testada.

## Trilha

```bash
python3 ferramentas/montar.py ep001-kodak --trilha music/long-note-four.mp3
```

Use a mesma trilha na prévia e no vídeo completo. O crédito exigido está em `scripts/ep001-kodak/creditos.md`.
