# Leitor de Prints de Tacógrafo - Streamlit

App em Streamlit para ler vários prints da página de consulta do cronotacógrafo do Inmetro/RBMLQ e gerar CSV.

## O que ele extrai

- `placa`
- `doc_tacografo`
- `data_emissao_tacografo`
- `data_validade_tacografo`
- `situacao_tacografo`
- `observacao_tacografo`
- `arquivo_origem`
- `confianca_leitura`

Quando o print mostra **Nenhum resultado encontrado**, o app preenche:

- `situacao_tacografo = SEM REGISTRO`

## Como rodar no computador

```bash
pip install -r requirements.txt
streamlit run app.py
```

Também é necessário ter o Tesseract instalado no computador.

## Como publicar no Streamlit Cloud

1. Crie um repositório no GitHub.
2. Envie estes arquivos:
   - `app.py`
   - `requirements.txt`
   - `packages.txt`
   - `README.md`
3. Acesse o Streamlit Cloud.
4. Clique em **New app**.
5. Selecione seu repositório e o arquivo `app.py`.
6. Clique em **Deploy**.

O arquivo `packages.txt` instala o Tesseract no ambiente do Streamlit Cloud.

## Observação

OCR em print depende da nitidez da imagem. Por isso o app mostra uma tabela editável antes de gerar o CSV final.
