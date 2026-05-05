import re
import unicodedata
from typing import Dict, List, Tuple

import pandas as pd
import pytesseract
import streamlit as st
from PIL import Image, ImageOps, ImageEnhance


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


def preparar_imagem(img: Image.Image) -> Image.Image:
    """
    Versão leve, sem OpenCV, para evitar lentidão e erro de build no Streamlit Cloud.
    """
    img = img.convert("L")

    largura, altura = img.size
    if largura < 1400:
        fator = 1400 / largura
        nova_altura = int(altura * fator)
        img = img.resize((1400, nova_altura), Image.Resampling.LANCZOS)

    img = ImageOps.autocontrast(img)
    img = ImageEnhance.Contrast(img).enhance(1.8)
    img = ImageEnhance.Sharpness(img).enhance(1.6)
    return img


def recortar_area_util(img: Image.Image) -> Image.Image:
    """
    Remove parcialmente as barras pretas/superiores e foca no miolo da página.
    Mantém campo Placa e tabela de resultado.
    """
    w, h = img.size
    topo = int(h * 0.10)
    baixo = int(h * 0.96)
    esquerda = int(w * 0.02)
    direita = int(w * 0.98)
    return img.crop((esquerda, topo, direita, baixo))


def ocr_imagem(img: Image.Image, timeout_segundos: int = 18) -> str:
    img = preparar_imagem(recortar_area_util(img))
    config = "--oem 3 --psm 6"
    try:
        texto = pytesseract.image_to_string(
            img,
            lang="por+eng",
            config=config,
            timeout=timeout_segundos,
        )
        return limpar_texto(texto)
    except RuntimeError as e:
        return f"ERRO_OCR_TIMEOUT: {e}"


def extrair_placa(texto: str, nome_arquivo: str = "") -> str:
    texto_u = texto.upper()

    # Placa após o rótulo Placa
    m = re.search(r"PLACA\s*[:\-]?\s*([A-Z]{3}[0-9][A-Z0-9][0-9]{2})", texto_u)
    if m:
        return normalizar_placa(m.group(1))

    # Padrão geral de placa brasileira antiga ou Mercosul
    candidatos = re.findall(r"\b[A-Z]{3}[0-9][A-Z0-9][0-9]{2}\b", texto_u)
    candidatos = [c for c in candidatos if c not in {"INMETRO"}]
    if candidatos:
        return normalizar_placa(candidatos[0])

    # Recurso pelo nome do arquivo, caso a usuária renomeie o print com a placa
    nome_u = nome_arquivo.upper()
    candidatos = re.findall(r"[A-Z]{3}[0-9][A-Z0-9][0-9]{2}", nome_u)
    if candidatos:
        return normalizar_placa(candidatos[0])

    return ""


def extrair_datas(texto: str) -> List[str]:
    return re.findall(r"\b\d{2}/\d{2}/\d{4}\b", texto)


def extrair_doc(texto: str, datas: List[str]) -> str:
    texto_u = texto.upper()

    # Documento com P
    docs = re.findall(r"\bP\s*0?\d{7,10}\b", texto_u)
    if docs:
        return re.sub(r"\s+", "", docs[0])

    # Número longo próximo da primeira data
    if datas:
        idx = texto_u.find(datas[0])
        antes = texto_u[max(0, idx - 60):idx]
        nums = re.findall(r"\d{8,10}", antes)
        if nums:
            return "P" + nums[-1]

    nums = re.findall(r"\b\d{8,10}\b", texto_u)
    if nums:
        return "P" + nums[0]

    return ""


def extrair_situacao(texto: str) -> str:
    texto_n = sem_acentos(texto.upper())

    if "NENHUM RESULTADO ENCONTRADO" in texto_n:
        return "SEM REGISTRO"

    # OCR às vezes erra "Nenhum", então aceitamos só "resultado encontrado" quando aparecer no bloco azul.
    if "RESULTADO ENCONTRADO" in texto_n and "NENHUM" in texto_n:
        return "SEM REGISTRO"

    if re.search(r"\bVENCID[OA]\b", texto_n):
        return "VENCIDO"
    if re.search(r"\bATIV[OA]\b", texto_n):
        return "ATIVO"

    return ""


def calcular_confianca(registro: Dict[str, str]) -> str:
    if registro["situacao_tacografo"] == "SEM REGISTRO":
        return "ALTA" if registro["placa"] else "MEDIA"

    principais = [
        registro["placa"],
        registro["doc_tacografo"],
        registro["data_emissao_tacografo"],
        registro["data_validade_tacografo"],
        registro["situacao_tacografo"],
    ]
    preenchidos = sum(1 for c in principais if c)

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

    if texto.startswith("ERRO_OCR_TIMEOUT"):
        situacao = ""
        obs = "OCR excedeu o tempo limite; revisar manualmente ou tentar print mais nítido."
    elif situacao == "SEM REGISTRO":
        obs = "Nenhum resultado encontrado na consulta do cronotacógrafo."
    else:
        doc = extrair_doc(texto, datas)
        if len(datas) >= 1:
            emissao = datas[0]
        if len(datas) >= 2:
            validade = datas[1]

        if situacao == "VENCIDO":
            obs = "Certificado de cronotacógrafo vencido."
        elif situacao == "ATIVO":
            obs = "Certificado de cronotacógrafo ativo."
        else:
            obs = "Situação não identificada automaticamente; revisar."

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
    registro["confianca_leitura"] = calcular_confianca(registro)
    return registro, texto


def csv_texto(df: pd.DataFrame) -> str:
    return df.to_csv(index=False, sep=";", encoding="utf-8")


st.title("Leitor inteligente de prints de tacógrafo")
st.write(
    "Versão leve para Streamlit Cloud. Carregue vários prints, revise a tabela e copie o CSV."
)

st.warning(
    "Dica: para não travar, teste primeiro com 3 a 5 prints. Depois aumente o lote. "
    "Cada imagem tem limite de tempo de OCR; se uma falhar, o app continua com as demais."
)

arquivos = st.file_uploader(
    "Carregar prints do cronotacógrafo",
    type=["png", "jpg", "jpeg", "webp"],
    accept_multiple_files=True,
)

if not arquivos:
    st.info("Envie os prints para iniciar.")
    st.stop()

registros = []
textos_ocr = {}
barra = st.progress(0)
status = st.empty()

for i, arq in enumerate(arquivos, start=1):
    status.write(f"Lendo {i}/{len(arquivos)}: {arq.name}")
    img = Image.open(arq)
    registro, texto = analisar_print(img, arq.name)
    registros.append(registro)
    textos_ocr[arq.name] = texto
    barra.progress(i / len(arquivos))

status.success("Leitura concluída. Confira a tabela antes de copiar o CSV.")

df = pd.DataFrame(registros, columns=COLUNAS)

st.subheader("Resumo")
c1, c2, c3, c4 = st.columns(4)
c1.metric("Total", len(df))
c2.metric("Ativos", int((df["situacao_tacografo"] == "ATIVO").sum()))
c3.metric("Vencidos", int((df["situacao_tacografo"] == "VENCIDO").sum()))
c4.metric("Sem registro", int((df["situacao_tacografo"] == "SEM REGISTRO").sum()))

st.subheader("Tabela para revisão")
df_editado = st.data_editor(
    df,
    use_container_width=True,
    num_rows="dynamic",
    hide_index=True,
)

saida = csv_texto(df_editado)

st.subheader("CSV para copiar e colar aqui")
st.text_area("CSV", value=saida, height=300)

st.download_button(
    "Baixar CSV",
    data=saida.encode("utf-8-sig"),
    file_name="tacografos_extraidos.csv",
    mime="text/csv",
)

with st.expander("OCR bruto para conferência"):
    for nome, texto in textos_ocr.items():
        st.markdown(f"**{nome}**")
        st.code(texto)
