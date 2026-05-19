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


def create_api_session() -> str | None:
    try:
        response = requests.post(f"{API_BASE_URL}/api/v1/sessions", timeout=30)
        response.raise_for_status()
        return response.json()["session_id"]
    except Exception as exc:
        st.error(f"No se pudo crear la sesión conversacional: {exc}")
        return None

# ─── Configuración de página ─────────────────────────────────────────────────
st.set_page_config(
    page_title="Estimador CAG",
    page_icon="📐",
    layout="wide",
)

# ─── Estado de sesión ────────────────────────────────────────────────────────
if "last_result" not in st.session_state:
    st.session_state.last_result = None
if "project_metadata" not in st.session_state:
    st.session_state.project_metadata = None
if "session_id" not in st.session_state:
    st.session_state.session_id = create_api_session()

# ─── Panel lateral ───────────────────────────────────────────────────────────
with st.sidebar:
    st.title("⚙️ Configuración")
    st.info(
        f"**Proveedor:** {settings.llm_provider}\n\n"
        f"**Modelo:** {settings.openai_model if settings.llm_provider == 'openai' else settings.anthropic_model}"
    )
    if st.session_state.session_id:
        st.caption(f"Sesión: `{st.session_state.session_id}`")
    st.divider()
    if st.button("Nueva conversación", use_container_width=True):
        st.session_state.session_id = create_api_session()
        st.session_state.last_result = None
        st.session_state.project_metadata = None
        st.rerun()

    if st.button("🗑️ Limpiar resultado"):
        st.session_state.last_result = None
        st.rerun()

    if st.session_state.project_metadata:
        st.divider()
        st.subheader("Project metadata")
        st.json(st.session_state.project_metadata)

# ─── Formulario principal ────────────────────────────────────────────────────
st.title("📐 Estimador CAG")
st.caption("Rellena el formulario para obtener una estimación de software estructurada.")

with st.form("estimation_form"):
    description = st.text_area(
        "Descripción del proyecto",
        placeholder="Describe el proyecto de software que necesitas estimar (mínimo 20 caracteres)...",
        height=200,
    )

    attachments = st.file_uploader(
        "Adjuntos",
        type=["pdf", "docx"],
        accept_multiple_files=True,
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
    if not st.session_state.session_id:
        st.error("No hay una sesión activa. Crea una nueva conversación.")
    elif len(description.strip()) < 20:
        st.error("La descripción debe tener al menos 20 caracteres.")
    else:
        data = {
            "transcript": description.strip(),
            "project_type": project_type,
            "detail_level": detail_level,
            "output_format": output_format,
        }
        files = [
            ("attachments", (file.name, file.getvalue(), file.type))
            for file in attachments
        ]
        with st.spinner("Generando estimación..."):
            try:
                response = requests.post(
                    f"{API_BASE_URL}/api/v1/sessions/{st.session_state.session_id}/estimate",
                    data=data,
                    files=files,
                    timeout=120,
                )
                response.raise_for_status()
                st.session_state.last_result = response.json()
                st.session_state.project_metadata = st.session_state.last_result.get(
                    "project_metadata"
                )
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
    output = result.get("output", {})

    st.divider()
    st.subheader("📋 Estimación generada")
    st.caption(f"Versión del prompt: `{result.get('prompt_version', '—')}`")
    if result.get("session_id"):
        st.caption(f"Sesión: `{result['session_id']}`")

    # Métricas resumen
    col_h, col_d = st.columns(2)
    col_h.metric("Total horas", f"{output.get('total_horas', 0)} h")
    col_d.metric("Duración estimada", output.get("duracion_estimada", "—"))
    st.markdown(f"**Equipo recomendado:** {output.get('equipo_recomendado', '—')}")

    st.divider()

    # Contenido principal según formato
    if output.get("fases"):
        st.subheader("Fases del proyecto")
        st.dataframe(output["fases"], use_container_width=True, hide_index=True)
    elif output.get("tareas"):
        st.subheader("Líneas de trabajo")
        st.dataframe(output["tareas"], use_container_width=True, hide_index=True)
    elif output.get("narrativa"):
        st.markdown(output["narrativa"])

    # Riesgos
    if output.get("riesgos"):
        st.subheader("⚠️ Riesgos")
        st.dataframe(output["riesgos"], use_container_width=True, hide_index=True)

    # Notas adicionales
    if output.get("notas"):
        st.info(f"📝 {output['notas']}")

