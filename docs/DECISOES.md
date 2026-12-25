# Decisões técnicas

| Data | Decisão | Motivo |
|---|---|---|
| 2026-12-24 | O celular gera os vídeos; o GitHub guarda código, textos, fontes e licenças | Funciona sem computador; o GitHub recusa arquivos acima de 100 MB |
| 2026-12-24 | Python, FFmpeg, Edge-TTS e Pillow | Gratuitos; os três primeiros já foram informados como instalados no Termux |
| 2026-12-24 | Pastas por tipo, com uma subpasta por episódio | Atende à estrutura pedida e à regra de uma pasta de trabalho por episódio |
| 2026-12-24 | Legendas a partir dos tempos da narração | Evita rodar transcrição por IA no celular |
| 2026-12-24 | O verificador cobra a presença das imagens no celular; no GitHub usa `--sem-midia` | As imagens não são enviadas ao GitHub, então lá elas sempre faltariam |
| 2026-12-24 | O nome do áudio de cada capítulo leva um código do texto e da voz | Refaz só o que mudou, guarda versões antigas e permite trocar a ordem dos capítulos |
| 2026-12-24 | Roteiro da Kodak aprovado pelo dono | Texto narrado do PR 5; as cenas foram marcadas depois, sem mudar a narração |
| 2026-12-24 | Thumbnail da Kodak aprovada pelo dono: torre e "ELA VIU O FIM CHEGAR" | A aprovação vale para a capa, não para o vídeo nem para os merges |
| 2026-12-24 | O vídeo é renderizado uma cena por vez, com reaproveitamento | Memória estável em celular; mudar uma cena não refaz o resto |
| 2026-12-24 | As cenas são marcadas dentro do roteiro | A imagem entra na palavra certa sem digitar tempos |
| 2026-12-24 | O vídeo completo exige aprovação registrada da prévia atual | Cumpre a regra de aprovação humana mesmo por engano |
| 2026-12-24 | Prévia da Kodak aprovada pelo dono: voz, ritmo e legendas | Gerada no celular dele, em 720p, em 47 s. Falta a trilha; os merges têm autorização própria |
| 2026-12-24 | Voz Jeff, do Piper, no lugar de Antonio, do Edge-TTS | Escolha do dono. A ficha da voz informa dados CC0; os termos do Edge-TTS para canal monetizado não são claros |
| 2026-12-24 | Trilha da Kodak: Long Note Four, de Kevin MacLeod | Escolha do dono. CC BY 4.0: o crédito na descrição é obrigatório |
| 2026-12-24 | Nova prévia da Kodak aprovada, com a voz Jeff e a trilha Long Note Four | Aprovação do dono depois de assistir aos 45 segundos. Substitui a aprovação feita com a voz Antonio |
| 2026-12-24 | Mais fotos na segunda metade, sombra atrás das legendas e trava contra imagem provisória | O dono pediu para corrigir e lançar. A primeira montagem saiu com quadros cinza no lugar de 6 fotos |
| 2026-12-24 | 4 Shorts redesenhados na vertical pelo próprio sistema | O dono pediu 3 ou 4 cortes. Não gasta créditos do Real Oficial, que recebe os vídeos prontos |
| 2026-12-24 | A marca passa a se chamar Arquivos do Império | Escolha do dono, para ficar igual ao canal do YouTube. Já existe outro canal chamado Arquivo dos Impérios |
| 2026-12-25 | Episódio 2: Fordlândia, contada pela seringueira e pela conta de Ford | Escolha do dono, que pediu algo diferente do que já existe sobre o tema |
| 2026-12-25 | Roteiro de Fordlândia aprovado pelo dono | A aprovação vale para o texto, não para a capa, a prévia nem o merge |
| 2026-12-25 | Desenhos próprios guardados no repositório | São pequenos e nossos; mapas, conta e decreto diminuem as telas só de texto |
| 2026-12-25 | Capa "O FUNGO VENCEU FORD" e prévia de Fordlândia aprovadas pelo dono | Libera o vídeo completo, não a publicação nem o merge |
| 2026-12-25 | Vídeo completo e 4 Shorts de Fordlândia aprovados pelo dono | Aprovação depois de receber os arquivos; agendamento e merge têm autorização própria |

## Revisão com o ChatGPT

1. O dono passa o link ou o código do Pull Request ao ChatGPT, com o arquivo `AGENTS.md`.
2. A revisão volta como comentário no Pull Request ou colada na conversa com o Claude.
3. Cada sugestão é avaliada: aceita ou recusada, sempre com o motivo.
4. O que mudar o rumo do projeto entra na tabela acima. O dono dá a palavra final.
