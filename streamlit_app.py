"""
Streamlit Form Interface — Estimador CAG
Formulario tipado para el estimador de software. Sustituye el chat libre
por campos estructurados que producen un EstimationRequest.
"""

import requests
import streamlit as st
from dotenv import load_dotenv

load_dotenv()

from app.config import settings

API_BASE_URL = "http://localhost:8000"

# ─── Configuración de página ─────────────────────────────────────────────────
st.set_page_config(
    page_title="Estimador CAG",
    page_icon="📐",
    layout="wide",
)

# ─── Estado de sesión ────────────────────────────────────────────────────────
if "last_result" not in st.session_state:
    st.session_state.last_result = None

# ─── Panel lateral ───────────────────────────────────────────────────────────
with st.sidebar:
    st.title("⚙️ Configuración")
    st.info(
        f"**Proveedor:** {settings.llm_provider}\n\n"
        f"**Modelo:** {settings.openai_model if settings.llm_provider == 'openai' else settings.anthropic_model}"
    )
    st.divider()
    if st.button("🗑️ Limpiar resultado"):
        st.session_state.last_result = None
        st.rerun()

# ─── Formulario principal ────────────────────────────────────────────────────
st.title("📐 Estimador CAG")
st.caption("Rellena el formulario para obtener una estimación de software estructurada.")

with st.form("estimation_form"):
    description = st.text_area(
        "Descripción del proyecto",
        placeholder="Describe el proyecto de software que necesitas estimar (mínimo 20 caracteres)...",
        height=200,
    )

    col1, col2, col3 = st.columns(3)

    with col1:
        project_type = st.selectbox(
            "Tipo de proyecto",
            options=["mobile_app", "web_saas", "internal_tool", "data_pipeline"],
            format_func=lambda x: {
                "mobile_app": "App móvil",
                "web_saas": "Web / SaaS",
                "internal_tool": "Herramienta interna",
                "data_pipeline": "Pipeline de datos",
            }[x],
        )

    with col2:
        detail_level = st.selectbox(
            "Nivel de detalle",
            options=["summary", "medium", "detailed"],
            format_func=lambda x: {
                "summary": "Resumen",
                "medium": "Medio",
                "detailed": "Detallado",
            }[x],
        )

    with col3:
        output_format = st.selectbox(
            "Formato de salida",
            options=["phases_table", "line_items", "narrative"],
            format_func=lambda x: {
                "phases_table": "Tabla de fases",
                "line_items": "Líneas de trabajo",
                "narrative": "Narrativa",
            }[x],
        )

    submitted = st.form_submit_button("🚀 Estimar", use_container_width=True)

if submitted:
    if len(description.strip()) < 20:
        st.error("La descripción debe tener al menos 20 caracteres.")
    else:
        payload = {
            "description": description.strip(),
            "project_type": project_type,
            "detail_level": detail_level,
            "output_format": output_format,
        }
        with st.spinner("Generando estimación..."):
            try:
                response = requests.post(
                    f"{API_BASE_URL}/api/v1/estimate",
                    json=payload,
                    timeout=120,
                )
                response.raise_for_status()
                st.session_state.last_result = response.json()
            except requests.exceptions.ConnectionError:
                st.error(
                    "No se puede conectar con el servicio IA. "
                    "Asegúrate de que la API está corriendo en `http://localhost:8000`."
                )
            except requests.exceptions.HTTPError as exc:
                detail = exc.response.json().get("detail", str(exc))
                st.error(f"Error del servidor: {detail}")
            except Exception as exc:
                st.error(f"Error inesperado: {exc}")

# ─── Resultado ───────────────────────────────────────────────────────────────
if st.session_state.last_result:
    result = st.session_state.last_result
    st.divider()
    st.subheader("📋 Estimación generada")
    st.caption(f"Versión del prompt: `{result.get('prompt_version', '—')}`")
    st.markdown(result.get("text", ""))

