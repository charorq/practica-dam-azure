import io
import re
from contextlib import redirect_stdout
import streamlit as st
import dam_azure

st.set_page_config(page_title="DAM Azure Search", layout="wide")
st.title("Buscador Multimodal DAM (Azure)")

if "ver_indice" not in st.session_state:
    st.session_state["ver_indice"] = False

# --- Barra lateral: ingesta e inspección ---
with st.sidebar:
    st.header("Gestión del índice")

    if st.button("Crear / actualizar índice"):
        buf = io.StringIO()
        with st.spinner("Actualizando índice en Azure AI Search..."):
            with redirect_stdout(buf):
                dam_azure.crear_indice()
        st.code(buf.getvalue(), language="text")

    carpeta = st.text_input("Carpeta de imágenes", value="./imagenes")
    reprocesar = st.checkbox("Reprocesar imágenes ya subidas", value=False)
    refrescar_blobs = st.checkbox("Incluir blobs ya subidos en Azure", value=False)

    if st.button("Subir e indexar carpeta"):
        buf = io.StringIO()
        with st.spinner("Procesando imágenes con Azure Vision y Search..."):
            with redirect_stdout(buf):
                dam_azure.ingestar_carpeta(
                    carpeta,
                    forzar=reprocesar,
                    incluir_blobs_existentes=refrescar_blobs,
                )
        st.text_area("Log de ingesta", buf.getvalue(), height=180)

    st.divider()
    if st.button("Ver contenido del índice"):
        st.session_state["ver_indice"] = True

# --- Buscador principal (lenguaje natural en español) ---
col1, col2 = st.columns([4, 1])
with col1:
    frase = st.text_input(
        "Describe la imagen que buscas en español",
        placeholder="Ej: coche rosa, coche con cebra, coche rojo sin personas...",
    )
with col2:
    top = st.number_input("Máx. resultados", min_value=1, max_value=20, value=3)

if st.button("Buscar", type="primary") and frase.strip():
    st.session_state["ver_indice"] = False

    consulta_en, colores_en, otros_en, exclusiones = dam_azure.interpretar_lenguaje_natural(
        frase.strip()
    )
    todos_obligatorios = list(dict.fromkeys(colores_en + otros_en))

    c1, c2, c3 = st.columns(3)
    c1.metric("Búsqueda EN", consulta_en or "(solo filtro)")
    c2.metric("Obligatorios", ", ".join(todos_obligatorios) if todos_obligatorios else "Ninguno")
    c3.metric("Exclusiones", ", ".join(exclusiones) if exclusiones else "Ninguna")

    buf = io.StringIO()
    with st.spinner("Buscando en Azure AI Search..."):
        with redirect_stdout(buf):
            dam_azure.buscar(
                texto=consulta_en,
                incluir=todos_obligatorios,
                incluir_respaldo=colores_en,
                excluir=exclusiones,
                top=int(top),
            )

    salida = buf.getvalue()

    # Extraer bloques de resultados de la salida de consola
    bloques = re.split(r"\n(?=#\d+\s+Archivo:)", salida.strip())
    tarjetas = []
    for bloque in bloques:
        if not re.match(r"^#\d+\s+Archivo:", bloque.strip()):
            continue
        m_archivo = re.search(r"^#\d+\s+Archivo:\s+(.+)$", bloque.strip(), re.M)
        m_desc = re.search(r"Descripción IA\s*:\s*(.+)$", bloque, re.M)
        m_pers = re.search(r"Personas detec\.\s*:\s*(.+)$", bloque, re.M)
        m_etiq = re.search(r"Etiquetas\s*:\s*(.+)$", bloque, re.M)
        m_url = re.search(r"URL segura SAS\s*:\s*(.+)$", bloque, re.M)
        tarjetas.append(
            {
                "archivo": m_archivo.group(1).strip() if m_archivo else "Imagen",
                "desc": m_desc.group(1).strip() if m_desc else "",
                "personas": m_pers.group(1).strip() if m_pers else "",
                "etiquetas": m_etiq.group(1).strip() if m_etiq else "",
                "url": m_url.group(1).strip() if m_url else "",
            }
        )

    if tarjetas:
        st.subheader(f"Imágenes encontradas ({len(tarjetas)})")
        cols = st.columns(min(len(tarjetas), 3))
        for idx, item in enumerate(tarjetas):
            with cols[idx % 3]:
                if item["url"]:
                    st.image(item["url"], caption=item["archivo"], use_container_width=True)
                st.markdown(f"**{item['archivo']}** — Personas: `{item['personas']}`")
                if item["desc"]:
                    st.caption(item["desc"])
                if item["etiquetas"]:
                    st.markdown(f"`{item['etiquetas']}`")
    else:
        st.info("No se encontraron imágenes para esta consulta.")

    with st.expander("Ver traza completa de consola", expanded=False):
        st.code(salida, language="text")

# --- Vista de inspección del índice ---
if st.session_state.get("ver_indice"):
    st.subheader("Contenido actual del índice")
    buf = io.StringIO()
    with redirect_stdout(buf):
        dam_azure.inspeccionar_indice()
    st.code(buf.getvalue(), language="text")