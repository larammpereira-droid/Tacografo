# Leitor de Prints de Tacógrafo - Versão Diagnóstico

Esta versão evita travamento no Streamlit Cloud porque:

- não processa automaticamente ao carregar imagens;
- só processa quando você clica em "Processar imagens";
- limita a quantidade por lote;
- mostra diagnóstico do Tesseract;
- exibe erros na própria tabela;
- tem modo alternativo por texto copiado.

## Instalação no GitHub/Streamlit

Substitua todos os arquivos antigos do repositório por estes:

- app.py
- requirements.txt
- packages.txt
- README.md
- .gitignore

Depois, no Streamlit Cloud:

1. Manage app
2. Reboot app
3. Se necessário, clique em "Clear cache"

## Teste recomendado

Comece com 1 print. Depois 3. Depois 10.

Se a tela informar que o Tesseract não está disponível, confirme se `packages.txt` foi enviado ao GitHub e se o app foi reiniciado.
