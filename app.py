import re
import io
import unicodedata
from datetime import datetime
from typing import Dict, List, Tuple

import cv2
import numpy as np
import pandas as pd
import pytesseract
import streamlit as st
from PIL import Image


st.set_page_config(
    page_title="Leitor de Tacógrafos por Prints",
    page_icon="🚌",
    layout="wide",
)


COLUNAS = [
    "placa",
    "doc_tacografo",
    "data_emissao_tacografo",
    "data_validade_tacografo",
    "situacao_tacografo",
    "observacao_tacografo",
    "arquivo_origem",
    "confianca_leitura",
]


def limpar_texto(texto: str) -> str:
    texto = texto.replace("\x0c", " ")
    texto = texto.replace("\n", " ")
    texto = re.sub(r"\s+", " ", texto)
    return texto.strip()


def sem_acentos(txt: str) -> str:
    return "".join(
        c for c in unicodedata.normalize("NFD", txt)
        if unicodedata.category(c) != "Mn"
    )


def normalizar_placa(placa: str) -> str:
    return re.sub(r"[^A-Z0-9]", "", placa.upper())


def preprocessar_imagem(img: Image.Image) -> np.ndarray:
    """
    Prepara print de celular para OCR.
    Não corta a imagem automaticamente, pois os prints podem variar.
    """
    arr = np.array(img.convert("RGB"))
    gray = cv2.cvtColor(arr, cv2.COLOR_RGB2GRAY)

    # Aumenta a imagem para melhorar OCR em prints pequenos
    h, w = gray.shape[:2]
    scale = 2 if max(h, w) < 1800 else 1
    if scale > 1:
        gray = cv2.resize(gray, None, fx=scale, fy=scale, interpolation=cv2.INTER_CUBIC)

    # Reduz ruído e melhora contraste
    gray = cv2.bilateralFilter(gray, 7, 50, 50)
    gray = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)[1]

    return gray


def ocr_imagem(img: Image.Image) -> str:
    processada = preprocessar_imagem(img)

    # psm 6 costuma funcionar bem para tela com blocos de texto.
    config = "--oem 3 --psm 6"
    texto = pytesseract.image_to_string(processada, lang="por+eng", config=config)
    return limpar_texto(texto)


def extrair_placa(texto: str, nome_arquivo: str = "") -> str:
    texto_u = texto.upper()

    # Tenta localizar o texto logo depois de "Placa".
    m = re.search(r"PLACA\s*[:\-]?\s*([A-Z]{3}[0-9][A-Z0-9][0-9]{2})", texto_u)
    if m:
        return normalizar_placa(m.group(1))

    # Busca padrão Mercosul/antigo em qualquer parte do OCR.
    candidatos = re.findall(r"\b[A-Z]{3}[0-9][A-Z0-9][0-9]{2}\b", texto_u)
    candidatos = [c for c in candidatos if c not in {"INMETRO"}]
    if candidatos:
        return normalizar_placa(candidatos[0])

    # Último recurso: tentar pelo nome do arquivo.
    nome_u = nome_arquivo.upper()
    candidatos = re.findall(r"[A-Z]{3}[0-9][A-Z0-9][0-9]{2}", nome_u)
    if candidatos:
        return normalizar_placa(candidatos[0])

    return ""


def extrair_datas(texto: str) -> List[str]:
    datas = re.findall(r"\b\d{2}/\d{2}/\d{4}\b", texto)
    return datas


def extrair_doc(texto: str, datas: List[str]) -> str:
    """
    Procura documento de certificado do cronotacógrafo.
    Nos prints, às vezes o P fica cortado pelo scroll lateral; por isso aceitamos só números também.
    """
    texto_u = texto.upper()

    # Preferência: padrão com P.
    docs = re.findall(r"\bP\s*0?\d{7,10}\b", texto_u)
    if docs:
        return re.sub(r"\s+", "", docs[0])

    # Procura número antes da primeira data.
    if datas:
        idx = texto_u.find(datas[0])
        antes = texto_u[max(0, idx - 40):idx]
        nums = re.findall(r"\d{8,10}", antes)
        if nums:
            return "P" + nums[-1].lstrip(")") if not nums[-1].upper().startswith("P") else nums[-1]

    # Procura número grande perto de situação/datas.
    nums = re.findall(r"\b\d{8,10}\b", texto_u)
    if nums:
        return "P" + nums[0]

    return ""


def extrair_situacao(texto: str) -> str:
    texto_n = sem_acentos(texto.upper())
    if "NENHUM RESULTADO ENCONTRADO" in texto_n:
        return "SEM REGISTRO"
    if re.search(r"\bVENCID[OA]\b", texto_n):
        return "VENCIDO"
    if re.search(r"\bATIV[OA]\b", texto_n):
        return "ATIVO"
    return ""


def calcular_confianca(registro: Dict[str, str], texto: str) -> str:
    if registro["situacao_tacografo"] == "SEM REGISTRO":
        return "ALTA" if registro["placa"] else "MEDIA"

    campos_principais = [
        registro["placa"],
        registro["doc_tacografo"],
        registro["data_emissao_tacografo"],
        registro["data_validade_tacografo"],
        registro["situacao_tacografo"],
    ]
    preenchidos = sum(1 for c in campos_principais if c)

    if preenchidos == 5:
        return "ALTA"
    if preenchidos >= 3:
        return "MEDIA"
    return "BAIXA"


def analisar_print(img: Image.Image, nome_arquivo: str) -> Tuple[Dict[str, str], str]:
    texto = ocr_imagem(img)
    datas = extrair_datas(texto)
    situacao = extrair_situacao(texto)

    placa = extrair_placa(texto, nome_arquivo)
    doc = ""
    emissao = ""
    validade = ""
    obs = ""

    if situacao == "SEM REGISTRO":
        obs = "Nenhum resultado encontrado na consulta do cronotacógrafo."
    else:
        doc = extrair_doc(texto, datas)
        if len(datas) >= 1:
            emissao = datas[0]
        if len(datas) >= 2:
            validade = datas[1]
        if not situacao:
            obs = "Situação não identificada automaticamente; revisar."
        elif situacao == "VENCIDO":
            obs = "Certificado de cronotacógrafo vencido."
        elif situacao == "ATIVO":
            obs = "Certificado de cronotacógrafo ativo."

    registro = {
        "placa": placa,
        "doc_tacografo": doc,
        "data_emissao_tacografo": emissao,
        "data_validade_tacografo": validade,
        "situacao_tacografo": situacao,
        "observacao_tacografo": obs,
        "arquivo_origem": nome_arquivo,
        "confianca_leitura": "",
    }
    registro["confianca_leitura"] = calcular_confianca(registro, texto)
    return registro, texto


def dataframe_para_csv_texto(df: pd.DataFrame) -> str:
    return df.to_csv(index=False, sep=";", encoding="utf-8")


st.title("Leitor inteligente de prints de tacógrafo")
st.write(
    "Carregue vários prints da consulta do cronotacógrafo. "
    "O app faz OCR, identifica placa, documento, datas, situação e gera um CSV separado por ponto e vírgula."
)

with st.expander("Como usar", expanded=False):
    st.markdown(
        """
1. Exporte este projeto para o GitHub.
2. Abra pelo Streamlit.
3. Carregue os prints em lote.
4. Confira a tabela de revisão.
5. Copie o CSV gerado e cole no ChatGPT ou baixe o arquivo.

Para prints com a mensagem **Nenhum resultado encontrado**, o campo `situacao_tacografo` será preenchido como **SEM REGISTRO**.
        """
    )

arquivos = st.file_uploader(
    "Carregar prints do cronotacógrafo",
    type=["png", "jpg", "jpeg", "webp"],
    accept_multiple_files=True,
)

if not arquivos:
    st.info("Envie uma ou várias imagens para iniciar.")
    st.stop()

registros = []
textos_ocr = {}

with st.spinner("Lendo imagens e extraindo dados..."):
    for arq in arquivos:
        img = Image.open(arq)
        registro, texto = analisar_print(img, arq.name)
        registros.append(registro)
        textos_ocr[arq.name] = texto

df = pd.DataFrame(registros, columns=COLUNAS)

st.subheader("Tabela para revisão")
st.caption("Você pode corrigir manualmente qualquer campo antes de copiar ou baixar o CSV.")
df_editado = st.data_editor(
    df,
    use_container_width=True,
    num_rows="dynamic",
    hide_index=True,
)

csv_texto = dataframe_para_csv_texto(df_editado)

col1, col2, col3 = st.columns(3)
with col1:
    st.metric("Total de prints", len(df_editado))
with col2:
    st.metric("Ativos", int((df_editado["situacao_tacografo"] == "ATIVO").sum()))
with col3:
    st.metric(
        "Vencidos ou sem registro",
        int(df_editado["situacao_tacografo"].isin(["VENCIDO", "SEM REGISTRO"]).sum()),
    )

st.subheader("CSV para copiar e colar")
st.text_area(
    "Copie este texto e cole no ChatGPT",
    value=csv_texto,
    height=260,
)

st.download_button(
    "Baixar CSV",
    data=csv_texto.encode("utf-8-sig"),
    file_name="tacografos_extraidos.csv",
    mime="text/csv",
)

with st.expander("Ver OCR bruto por arquivo"):
    for nome, texto in textos_ocr.items():
        st.markdown(f"**{nome}**")
        st.code(texto)
