# Leitor de Prints de Tacógrafo - Streamlit

Versão leve do app, sem OpenCV, para evitar demora excessiva no Streamlit Cloud.

## Arquivos

- `app.py`
- `requirements.txt`
- `packages.txt`
- `README.md`
- `.gitignore`

## Publicação no Streamlit Cloud

1. Substitua os arquivos antigos do repositório por estes arquivos.
2. Faça commit no GitHub.
3. No Streamlit Cloud, clique em **Manage app**.
4. Clique em **Reboot app**.

## Como usar

1. Carregue primeiro 3 a 5 prints para teste.
2. Confira a tabela editável.
3. Copie o CSV gerado.
4. Se estiver tudo certo, envie lotes maiores.

## Observação importante

O OCR depende da qualidade do print. Por isso o app mostra o OCR bruto e permite correção manual antes de baixar ou copiar o CSV.
