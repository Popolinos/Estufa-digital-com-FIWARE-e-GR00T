# Publicar no GitHub

1. Crie um repositório vazio (sem README automático) com o nome desejado. A visibilidade fica a critério dos autores/professor. Não inclua pesos de terceiros; revise permissões e licenças dos materiais antes da publicação.
2. Extraia o ZIP, abra a pasta Estufa_Digital_PEL220, rode a homologação e preencha o endereço do repositório no apêndice do artigo (`artigo/repositorio.tex`) e o vídeo em `docs/demonstracao.md`. Recompile a versão final do artigo com a classe FEI.
3. No terminal:

```bash
git init -b main
git add .
git status --short
git commit -m "Entrega PEL220: Estufa Digital IoT + VLA"
git remote add origin https://github.com/SEU_USUARIO/SEU_REPOSITORIO.git
git push -u origin main
git tag -a entrega-final -m "Entrega final PEL220"
git push origin entrega-final
```

Substitua a URL pelo endereço real. Não use `git add -f` para arquivos ignorados. Confira se `.env`, `.local/`, credenciais, pesos, caches e resultados temporários não estão no staging. A tag deve apontar ao commit efetivamente validado. Se precisar atualizar após publicação, use um commit e uma nova versão em vez de mover a tag sem avisar o professor.
