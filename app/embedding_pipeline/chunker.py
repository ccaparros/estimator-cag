from __future__ import annotations

import tiktoken

from app.embedding_pipeline.schemas import Budget, Chunk

_ENCODING = tiktoken.encoding_for_model("text-embedding-3-small")


def _build_text(budget: Budget, component_name: str, component_description: str,
                tech_stack: list[str], complexity: str, estimated_hours: int) -> str:
    return (
        f"[Project: {budget.project_summary}]\n"
        f"[Client sector: {budget.client_metadata.sector} | "
        f"Year: {budget.year} | Main tech: {budget.main_technology}]\n\n"
        f"Component: {component_name}\n"
        f"Description: {component_description}\n"
        f"Tech stack: {', '.join(tech_stack)}\n"
        f"Complexity: {complexity}\n"
        f"Estimated hours: {estimated_hours}"
    )


class JSONStructuralChunker:
    """Structural chunker: one BudgetComponent → one Chunk."""

    def chunk(self, budgets: list[Budget]) -> list[Chunk]:
        chunks: list[Chunk] = []
        for budget in budgets:
            for component in budget.components:
                text = _build_text(
                    budget=budget,
                    component_name=component.name,
                    component_description=component.description,
                    tech_stack=component.tech_stack,
                    complexity=component.complexity,
                    estimated_hours=component.estimated_hours,
                )
                token_count = len(_ENCODING.encode(text))
                chunks.append(
                    Chunk(
                        chunk_id=f"{budget.budget_id}::{component.component_id}",
                        text=text,
                        metadata={
                            "budget_id": budget.budget_id,
                            "component_id": component.component_id,
                            "client_sector": budget.client_metadata.sector,
                            "main_technology": budget.main_technology,
                            "year": budget.year,
                            "complexity": component.complexity,
                            "estimated_hours": component.estimated_hours,
                        },
                        token_count=token_count,
                    )
                )
        return chunks
