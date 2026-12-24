# Regras do projeto

Valem para qualquer pessoa ou assistente (Claude, ChatGPT) que trabalhe aqui.

1. **Sem gasto novo.** Nada de APIs pagas, assinaturas ou créditos. Os minutos do Real Oficial são só para recortes e distribuição.
2. **Roda no Android.** Tudo precisa funcionar no Termux, sem computador. Preferir a biblioteca padrão do Python; dependência nova exige justificativa no Pull Request.
3. **Aprovação humana.** Antes do vídeo completo: identidade visual, amostra de voz, trecho de 30 a 60 segundos e thumbnail. Nada é publicado automaticamente.
4. **Fatos com fonte.** Cada afirmação do roteiro vai para `fontes.csv`. Contradições ficam registradas em `situacao`.
5. **Material com licença.** Cada arquivo em `assets/<episódio>/` precisa de uma linha em `licencas.csv`. Sem origem conhecida, não entra.
6. **Nada se apaga nem se substitui sem justificativa** no Pull Request.
7. **Branch e Pull Request** para toda mudança. O dono do projeto decide o merge.
8. **Identidade própria.** Não misturar com outros canais. Visual cinematográfico, nunca desenho animado.
9. **Não tocar em outros projetos** dentro de `~/NEXORBIN`.

Antes de enviar:

```bash
python3 ferramentas/verificar.py && python3 -m unittest discover -s testes
```
