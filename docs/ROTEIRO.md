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
