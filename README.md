# Arquivo dos Impérios

**Dinheiro • Poder • Negócios • História**

Sistema de produção de documentários para o YouTube, em português brasileiro, feito para rodar no Android (Termux), sem computador e sem APIs pagas.

> Todo império tem uma história. Nem todas foram contadas.

**Situação:** gera narração, legendas e vídeo a partir do roteiro. Falta produzir o primeiro episódio; veja o [plano](docs/PLANO.md).

## Usar no Termux

Entre na sua conta do GitHub (só na primeira vez):

```bash
pkg install git gh && gh auth login
```

Baixe o projeto:

```bash
gh repo clone tayronew408-web/Arquivo-dos-imperios ~/NEXORBIN/arquivo-dos-imperios
```

Se essa pasta já existir, por ter rodado o `etapa1.sh` avulso, use `~/NEXORBIN/arquivo-dos-imperios-git` no lugar. Nada precisa ser apagado.

Dentro da pasta do projeto, inspecione o celular:

```bash
bash ferramentas/etapa1.sh
```

Em celular mais simples, teste em 720p antes do teste pesado em 1080p:

```bash
bash ferramentas/etapa1.sh --com-720p
```

## Pastas

| Pasta | Conteúdo |
|---|---|
| `config/` | Marca e parâmetros de produção |
| `research/` | Fontes e verificação de fatos |
| `scripts/` | Roteiros |
| `assets/` | Imagens e registro de licenças |
| `narration/`, `subtitles/`, `music/` | Narração, legendas e trilha |
| `thumbnails/`, `previews/`, `renders/`, `shorts/` | Capas, prévias, vídeos finais e cortes |
| `ferramentas/`, `testes/` | Programas e testes |
| `logs/`, `reports/` | Registros e relatórios |

Cada episódio tem uma subpasta com o mesmo nome, como `ep001-kodak`. Áudios, imagens e vídeos ficam só no celular.

## Documentos

- [Regras do projeto](AGENTS.md)
- [Roteiro, voz, legendas e montagem](docs/ROTEIRO.md)
- [Plano de execução](docs/PLANO.md)
- [Decisões técnicas e revisão com o ChatGPT](docs/DECISOES.md)
