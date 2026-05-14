"""
Static context examples for the CAG architecture.

These examples are injected directly into the LLM prompt on every request.
They act as few-shot examples that guide the model toward the desired
estimation format and level of detail.
"""

ESTIMATION_EXAMPLES: list[dict] = [
    {
        "meeting_summary": (
            "El cliente necesita una plataforma web de gestión de inventario para su cadena "
            "de tiendas de electrónica (8 sucursales). La solución debe permitir a los empleados "
            "registrar entradas y salidas de producto con código de barras, visualizar el stock "
            "en tiempo real por sucursal, y generar alertas automáticas cuando un artículo caiga "
            "por debajo del mínimo configurado. Los gerentes necesitan un dashboard con métricas "
            "de rotación y un informe exportable a Excel. El sistema debe integrarse con su ERP "
            "actual (SAP Business One) vía API REST. Plazo solicitado: 3 meses."
        ),
        "estimation": """\
## Estimación: Plataforma de Gestión de Inventario Multi-Sucursal

### Desglose de tareas

| # | Tarea | Horas |
|---|-------|-------|
| 1 | Análisis de requisitos y diseño de arquitectura | 20 h |
| 2 | Diseño UI/UX (Figma + sistema de diseño) | 40 h |
| 3 | Backend API REST (CRUD inventario, alertas) | 80 h |
| 4 | Integración SAP Business One | 40 h |
| 5 | Módulo de escaneo de código de barras | 20 h |
| 6 | Dashboard con métricas y exportación Excel | 35 h |
| 7 | Autenticación, roles y permisos | 25 h |
| 8 | Testing (unitario + integración + UAT) | 30 h |
| 9 | Despliegue y documentación | 15 h |

**Total estimado: 305 horas**

### Equipo recomendado
- 2 desarrolladores full-stack senior
- 1 diseñador UX (part-time, primeras 4 semanas)
- 1 QA engineer (part-time, últimas 4 semanas)

### Duración estimada
10–12 semanas (3 meses) con equipo completo.

### Notas
- El mayor riesgo es la integración SAP; recomendamos un spike técnico en la semana 1.
- El cliente deberá proporcionar acceso a un sandbox de SAP Business One antes de comenzar.
""",
    },
    {
        "meeting_summary": (
            "El cliente tiene una tienda de ropa online (Shopify) y quiere una app móvil nativa "
            "para iOS y Android que replique las funcionalidades principales de su tienda: "
            "catálogo de productos con filtros, carrito de compra, proceso de pago con tarjeta "
            "y PayPal, historial de pedidos y notificaciones push para ofertas. El diseño debe "
            "seguir su identidad de marca ya definida. Quieren publicar en App Store y Google "
            "Play en menos de 2 meses. Tienen presupuesto ajustado y prefieren una sola base "
            "de código compartida."
        ),
        "estimation": """\
## Estimación: App Móvil E-Commerce (iOS + Android)

### Desglose de tareas

| # | Tarea | Horas |
|---|-------|-------|
| 1 | Setup proyecto React Native + CI/CD | 15 h |
| 2 | Integración API Shopify (catálogo, carrito, pedidos) | 50 h |
| 3 | Pantallas: Home, Catálogo, Detalle de producto | 35 h |
| 4 | Carrito de compra y checkout | 30 h |
| 5 | Integración Stripe + PayPal SDK | 25 h |
| 6 | Autenticación (email + OAuth social) | 20 h |
| 7 | Historial de pedidos y perfil de usuario | 15 h |
| 8 | Notificaciones push (Firebase Cloud Messaging) | 15 h |
| 9 | Adaptación de identidad de marca / theming | 10 h |
| 10 | QA en dispositivos físicos (iOS + Android) | 20 h |
| 11 | Preparación y envío a App Store / Google Play | 10 h |

**Total estimado: 245 horas**

### Equipo recomendado
- 1 desarrollador React Native senior
- 1 desarrollador React Native mid (apoyo en pantallas y QA)
- 1 QA (part-time, semanas 6–8)

### Duración estimada
8 semanas con equipo de 2 desarrolladores trabajando en paralelo.

### Notas
- React Native permite compartir ~85 % del código entre iOS y Android.
- La integración PayPal requiere revisión de cumplimiento PCI; añadir 1 semana de buffer.
- El proceso de revisión de Apple puede demorar 3–7 días hábiles; planificar con anticipación.
""",
    },
]


def format_examples_for_prompt() -> str:
    """Serialize ESTIMATION_EXAMPLES into a readable block for the LLM prompt."""
    blocks: list[str] = []
    for i, example in enumerate(ESTIMATION_EXAMPLES, start=1):
        blocks.append(
            f"--- EJEMPLO {i} ---\n"
            f"RESUMEN DE REUNIÓN:\n{example['meeting_summary']}\n\n"
            f"ESTIMACIÓN GENERADA:\n{example['estimation']}"
        )
    return "\n\n".join(blocks)
