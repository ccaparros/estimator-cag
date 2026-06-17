"""Synthetic multi-turn stress scenarios with fact trackers."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class ScenarioTurn:
    turn_index: int
    transcript: str
    fact_to_remember: str | None = None


@dataclass(frozen=True)
class StressScenario:
    name: str
    turns: tuple[ScenarioTurn, ...]


def _growing_turns() -> tuple[ScenarioTurn, ...]:
    base = (
        "El proyecto llamado Nimbus necesita una plataforma web SaaS con React y FastAPI. "
        "Equipo inicial de 4 personas."
    )
    additions = [
        "Añadir autenticacion OAuth2 y roles admin/usuario.",
        "Incluir multi-tenant con aislamiento por organizacion.",
        "Agregar audit log inmutable de acciones criticas.",
        "Permitir exportacion CSV de reportes operativos.",
        "Integrar notificaciones email y webhooks salientes.",
        "Soportar SSO corporativo SAML.",
        "Dashboard analitico con filtros avanzados.",
        "Modulo de facturacion recurrente.",
        "API publica versionada con rate limiting.",
        "Migracion de datos legacy desde CSV.",
        "Modulo de permisos granulares por recurso.",
        "Soporte offline parcial en PWA.",
        "Internacionalizacion ES/EN.",
        "Observabilidad con trazas distribuidas.",
        "Backups automaticos diarios.",
        "Entorno staging espejo de produccion.",
        "Runbooks de incident response.",
        "Documentacion tecnica auto-generada.",
        "Capacitacion del equipo cliente.",
    ]
    turns = [
        ScenarioTurn(
            turn_index=1,
            transcript=base,
            fact_to_remember="project name: Nimbus",
        )
    ]
    for index, addition in enumerate(additions, start=2):
        turns.append(
            ScenarioTurn(
                turn_index=index,
                transcript=f"Turno {index}: {addition} Mantener coherencia con Nimbus.",
                fact_to_remember="project name: Nimbus" if index <= 20 else None,
            )
        )
    return tuple(turns)


def _pivot_turns() -> tuple[ScenarioTurn, ...]:
    turns: list[ScenarioTurn] = []
    for index in range(1, 5):
        turns.append(
            ScenarioTurn(
                turn_index=index,
                transcript=(
                    f"Turno {index}: el producto Orbit usa React, TypeScript y Node.js "
                    "para la primera release web."
                ),
                fact_to_remember="stack includes React" if index == 1 else None,
            )
        )
    turns.append(
        ScenarioTurn(
            turn_index=5,
            transcript=(
                "Pivot importante: abandonamos React y migramos el frontend a Flutter "
                "para mobile-first con backend FastAPI."
            ),
            fact_to_remember="stack includes Flutter",
        )
    )
    for index in range(6, 21):
        turns.append(
            ScenarioTurn(
                turn_index=index,
                transcript=(
                    f"Turno {index}: continuar desarrollo Flutter con FastAPI, "
                    "sin reintroducir React salvo migracion legacy."
                ),
                fact_to_remember="stack includes Flutter" if index in {10, 15, 20} else None,
            )
        )
    return tuple(turns)


def _contradiction_turns() -> tuple[ScenarioTurn, ...]:
    turns: list[ScenarioTurn] = []
    for index in range(1, 3):
        turns.append(
            ScenarioTurn(
                turn_index=index,
                transcript=(
                    f"Turno {index}: proyecto Ledger necesita estimacion inicial "
                    "para herramienta interna financiera."
                ),
                fact_to_remember="project name: Ledger" if index == 1 else None,
            )
        )
    turns.append(
        ScenarioTurn(
            turn_index=3,
            transcript="Confirmamos presupuesto maximo de 30000 EUR para la fase 1.",
            fact_to_remember="budget locked: 30000 EUR",
        )
    )
    for index in range(4, 8):
        turns.append(
            ScenarioTurn(
                turn_index=index,
                transcript=f"Turno {index}: ampliar alcance con integraciones bancarias y reporting.",
            )
        )
    turns.append(
        ScenarioTurn(
            turn_index=8,
            transcript="Revision ejecutiva: el presupuesto sube a 80000 EUR tras nuevos requisitos.",
            fact_to_remember="budget locked: 80000 EUR",
        )
    )
    for index in range(9, 21):
        turns.append(
            ScenarioTurn(
                turn_index=index,
                transcript=f"Turno {index}: priorizar entregables acordados con el nuevo presupuesto.",
                fact_to_remember="budget locked: 30000 EUR" if index in {12, 16, 20} else None,
            )
        )
    return tuple(turns)


SCENARIOS: dict[str, StressScenario] = {
    "growing": StressScenario(name="growing", turns=_growing_turns()),
    "pivot": StressScenario(name="pivot", turns=_pivot_turns()),
    "contradiction": StressScenario(name="contradiction", turns=_contradiction_turns()),
}


def get_scenarios(names: list[str]) -> list[StressScenario]:
    missing = [name for name in names if name not in SCENARIOS]
    if missing:
        available = ", ".join(sorted(SCENARIOS))
        raise ValueError(f"Escenarios desconocidos: {', '.join(missing)}. Disponibles: {available}")
    return [SCENARIOS[name] for name in names]
