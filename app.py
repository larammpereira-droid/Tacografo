import re
import unicodedata
from typing import Dict, List, Tuple

import pandas as pd
import streamlit as st
from PIL import Image, ImageOps, ImageEnhance

try:
    import pytesseract
except Exception as e:
    pytesseract = None
    IMPORT_TESSERACT_ERROR = str(e)
else:
    IMPORT_TESSERACT_ERROR = ""


st.set_page_config(
    page_title="Leitor de Tacógrafos",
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
    img = img.convert("L")
    largura, altura = img.size

    # Limita imagem muito grande para evitar travar no Streamlit Cloud.
    max_largura = 1400
    if largura > max_largura:
        fator = max_largura / largura
        img = img.resize((max_largura, int(altura * fator)), Image.Resampling.LANCZOS)
    elif largura < 900:
        fator = 900 / largura
        img = img.resize((900, int(altura * fator)), Image.Resampling.LANCZOS)

    img = ImageOps.autocontrast(img)
    img = ImageEnhance.Contrast(img).enhance(1.7)
    img = ImageEnhance.Sharpness(img).enhance(1.4)
    return img


def recortar_area_util(img: Image.Image) -> Image.Image:
    # Mantém quase tudo. Evita cortar demais, pois os prints variam.
    w, h = img.size
    return img.crop((0, int(h * 0.06), w, int(h * 0.98)))


def verificar_tesseract() -> Tuple[bool, str]:
    if pytesseract is None:
        return False, f"pytesseract não importou: {IMPORT_TESSERACT_ERROR}"
    try:
        versao = pytesseract.get_tesseract_version()
        return True, f"Tesseract OK. Versão: {versao}"
    except Exception as e:
        return False, f"Tesseract não disponível no servidor: {e}"


def ocr_imagem(img: Image.Image, timeout_segundos: int = 12) -> str:
    ok, msg = verificar_tesseract()
    if not ok:
        return "ERRO_TESSERACT: " + msg

    img = preparar_imagem(recortar_area_util(img))

    # Primeiro tenta português + inglês. Se falhar por idioma, tenta inglês puro.
    try:
        return limpar_texto(
            pytesseract.image_to_string(
                img,
                lang="por+eng",
                config="--oem 3 --psm 6",
                timeout=timeout_segundos,
            )
        )
    except Exception as e1:
        try:
            return limpar_texto(
                pytesseract.image_to_string(
                    img,
                    lang="eng",
                    config="--oem 3 --psm 6",
                    timeout=timeout_segundos,
                )
            )
        except Exception as e2:
            return f"ERRO_OCR: por+eng={e1}; eng={e2}"


def extrair_placa(texto: str, nome_arquivo: str = "") -> str:
    texto_u = texto.upper()

    m = re.search(r"PLACA\s*[:\-]?\s*([A-Z]{3}[0-9][A-Z0-9][0-9]{2})", texto_u)
    if m:
        return normalizar_placa(m.group(1))

    candidatos = re.findall(r"\b[A-Z]{3}[0-9][A-Z0-9][0-9]{2}\b", texto_u)
    candidatos = [c for c in candidatos if c not in {"INMETRO"}]
    if candidatos:
        return normalizar_placa(candidatos[0])

    nome_u = nome_arquivo.upper()
    candidatos = re.findall(r"[A-Z]{3}[0-9][A-Z0-9][0-9]{2}", nome_u)
    if candidatos:
        return normalizar_placa(candidatos[0])

    return ""


def extrair_datas(texto: str) -> List[str]:
    return re.findall(r"\b\d{2}/\d{2}/\d{4}\b", texto)


def extrair_doc(texto: str, datas: List[str]) -> str:
    texto_u = texto.upper()

    docs = re.findall(r"\bP\s*0?\d{7,10}\b", texto_u)
    if docs:
        return re.sub(r"\s+", "", docs[0])

    if datas:
        idx = texto_u.find(datas[0])
        antes = texto_u[max(0, idx - 80):idx]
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
    if "NENHUM" in texto_n and "RESULTADO" in texto_n:
        return "SEM REGISTRO"
    if re.search(r"\bVENCID[OA]\b", texto_n):
        return "VENCIDO"
    if re.search(r"\bATIV[OA]\b", texto_n):
        return "ATIVO"
    return ""


def analisar_print(img: Image.Image, nome_arquivo: str) -> Tuple[Dict[str, str], str]:
    texto = ocr_imagem(img)
    datas = extrair_datas(texto)
    situacao = extrair_situacao(texto)
    placa = extrair_placa(texto, nome_arquivo)

    registro = {
        "placa": placa,
        "doc_tacografo": "",
        "data_emissao_tacografo": "",
        "data_validade_tacografo": "",
        "situacao_tacografo": situacao,
        "observacao_tacografo": "",
        "arquivo_origem": nome_arquivo,
        "confianca_leitura": "BAIXA",
    }

    if texto.startswith("ERRO_TESSERACT") or texto.startswith("ERRO_OCR"):
        registro["observacao_tacografo"] = texto[:300]
        return registro, texto

    if situacao == "SEM REGISTRO":
        registro["observacao_tacografo"] = "Nenhum resultado encontrado."
        registro["confianca_leitura"] = "ALTA" if placa else "MEDIA"
        return registro, texto

    registro["doc_tacografo"] = extrair_doc(texto, datas)
    if len(datas) >= 1:
        registro["data_emissao_tacografo"] = datas[0]
    if len(datas) >= 2:
        registro["data_validade_tacografo"] = datas[1]

    if situacao == "ATIVO":
        registro["observacao_tacografo"] = "Certificado ativo."
    elif situacao == "VENCIDO":
        registro["observacao_tacografo"] = "Certificado vencido."
    else:
        registro["observacao_tacografo"] = "Situação não identificada; revisar."

    preenchidos = sum(bool(registro[c]) for c in [
        "placa",
        "doc_tacografo",
        "data_emissao_tacografo",
        "data_validade_tacografo",
        "situacao_tacografo",
    ])
    registro["confianca_leitura"] = "ALTA" if preenchidos == 5 else ("MEDIA" if preenchidos >= 3 else "BAIXA")
    return registro, texto


def df_para_csv(df: pd.DataFrame) -> str:
    return df.to_csv(index=False, sep=";", encoding="utf-8")


st.title("Leitor de Prints de Tacógrafo")
st.caption("Versão com diagnóstico e processamento manual para evitar travamento no Streamlit Cloud.")

ok_tess, msg_tess = verificar_tesseract()
if ok_tess:
    st.success(msg_tess)
else:
    st.error(msg_tess)
    st.info(
        "Se aparecer erro de Tesseract, confirme se o arquivo packages.txt está no GitHub "
        "com as linhas: tesseract-ocr e tesseract-ocr-por."
    )

with st.expander("Modo alternativo se o OCR não funcionar"):
    st.write(
        "Você pode colar aqui textos copiados do Google Lens ou da própria consulta. "
        "Depois clique em Processar texto colado."
    )
    texto_colado = st.text_area("Texto bruto", height=120)
    if st.button("Processar texto colado"):
        registro, texto = analisar_print(Image.new("RGB", (10, 10), "white"), "texto_colado")
        # Processa diretamente o texto colado, sem OCR.
        datas = extrair_datas(texto_colado)
        situacao = extrair_situacao(texto_colado)
        registro = {
            "placa": extrair_placa(texto_colado, ""),
            "doc_tacografo": "" if situacao == "SEM REGISTRO" else extrair_doc(texto_colado, datas),
            "data_emissao_tacografo": "" if situacao == "SEM REGISTRO" else (datas[0] if len(datas) > 0 else ""),
            "data_validade_tacografo": "" if situacao == "SEM REGISTRO" else (datas[1] if len(datas) > 1 else ""),
            "situacao_tacografo": situacao,
            "observacao_tacografo": "Texto colado processado.",
            "arquivo_origem": "texto_colado",
            "confianca_leitura": "MEDIA",
        }
        st.dataframe(pd.DataFrame([registro]))
        st.code(df_para_csv(pd.DataFrame([registro], columns=COLUNAS)))

arquivos = st.file_uploader(
    "Carregue os prints",
    type=["png", "jpg", "jpeg", "webp"],
    accept_multiple_files=True,
)

limite = st.number_input(
    "Quantidade máxima de imagens para processar agora",
    min_value=1,
    max_value=50,
    value=10,
    step=1,
)

if "registros" not in st.session_state:
    st.session_state["registros"] = []
if "ocr_bruto" not in st.session_state:
    st.session_state["ocr_bruto"] = {}

if arquivos:
    st.write(f"{len(arquivos)} arquivo(s) carregado(s).")
    st.warning("Clique no botão abaixo para iniciar. O app não processa automaticamente.")

    if st.button("Processar imagens", type="primary"):
        selecionados = arquivos[:int(limite)]
        barra = st.progress(0)
        status = st.empty()

        novos = []
        for i, arq in enumerate(selecionados, start=1):
            status.write(f"Processando {i}/{len(selecionados)}: {arq.name}")
            try:
                img = Image.open(arq)
                registro, texto = analisar_print(img, arq.name)
            except Exception as e:
                registro = {
                    "placa": "",
                    "doc_tacografo": "",
                    "data_emissao_tacografo": "",
                    "data_validade_tacografo": "",
                    "situacao_tacografo": "",
                    "observacao_tacografo": f"Erro ao abrir/processar imagem: {e}",
                    "arquivo_origem": arq.name,
                    "confianca_leitura": "BAIXA",
                }
                texto = str(e)

            novos.append(registro)
            st.session_state["ocr_bruto"][arq.name] = texto
            barra.progress(i / len(selecionados))

        st.session_state["registros"].extend(novos)
        status.success("Processamento finalizado.")

if st.session_state["registros"]:
    df = pd.DataFrame(st.session_state["registros"], columns=COLUNAS)

    st.subheader("Resumo")
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Total processado", len(df))
    c2.metric("Ativos", int((df["situacao_tacografo"] == "ATIVO").sum()))
    c3.metric("Vencidos", int((df["situacao_tacografo"] == "VENCIDO").sum()))
    c4.metric("Sem registro", int((df["situacao_tacografo"] == "SEM REGISTRO").sum()))

    st.subheader("Tabela para revisar/corrigir")
    df_editado = st.data_editor(
        df,
        use_container_width=True,
        num_rows="dynamic",
        hide_index=True,
    )

    saida = df_para_csv(df_editado)

    st.subheader("CSV para copiar e colar aqui")
    st.text_area("CSV", value=saida, height=300)

    st.download_button(
        "Baixar CSV",
        data=saida.encode("utf-8-sig"),
        file_name="tacografos_extraidos.csv",
        mime="text/csv",
    )

    if st.button("Limpar resultados da sessão"):
        st.session_state["registros"] = []
        st.session_state["ocr_bruto"] = {}
        st.rerun()

    with st.expander("OCR bruto"):
        for nome, texto in st.session_state["ocr_bruto"].items():
            st.markdown(f"**{nome}**")
            st.code(texto)
else:
    st.info("Nenhum resultado processado ainda.")
