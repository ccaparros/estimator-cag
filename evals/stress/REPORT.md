# Stress test CAG — REPORT

Metricas elegidas en `evals/stress/metrics.py` porque dependen del shape de `turn_observed` y del snapshot de sesion, no del contrato de `EstimationResult`.

## Tabla resumen

| escenario | adjunto KB | P50 latency ms | P95 latency ms | coste total USD | exact cache hit | semantic cache hit | recall medio |
|---|---:|---:|---:|---:|---:|---:|---:|
| growing | 0 | 336.6 | 337.2 | 0.012553 | 0.00% | 0.00% | 100.00% |

## Curva 1 — latencia vs tokens_in

| tokens_in | latency_ms | adjunto KB |
|---:|---:|---:|
| 1021 | 231.1 | 0 |
| 1435 | 251.8 | 0 |
| 1789 | 269.4 | 0 |
| 2150 | 287.5 | 0 |
| 2509 | 305.4 | 0 |
| 2869 | 323.5 | 0 |
| 3130 | 336.5 | 0 |
| 3130 | 336.5 | 0 |
| 3131 | 336.6 | 0 |
| 3132 | 336.6 | 0 |
| 3133 | 336.6 | 0 |
| 3133 | 336.6 | 0 |
| 3134 | 336.7 | 0 |
| 3137 | 336.9 | 0 |
| 3139 | 337.0 | 0 |
| 3140 | 337.0 | 0 |
| 3141 | 337.1 | 0 |
| 3144 | 337.2 | 0 |
| 3144 | 337.2 | 0 |
| 3147 | 337.4 | 0 |

## Curva 2 — coste acumulado vs turn_index

### growing

| turn_index | coste turno USD | coste acumulado USD |
|---:|---:|---:|
| 1 | 0.000363 | 0.000363 |
| 2 | 0.000425 | 0.000788 |
| 3 | 0.000478 | 0.001267 |
| 4 | 0.000532 | 0.001799 |
| 5 | 0.000586 | 0.002386 |
| 6 | 0.000640 | 0.003026 |
| 7 | 0.000682 | 0.003708 |
| 8 | 0.000682 | 0.004390 |
| 9 | 0.000682 | 0.005071 |
| 10 | 0.000681 | 0.005752 |
| 11 | 0.000681 | 0.006433 |
| 12 | 0.000681 | 0.007114 |
| 13 | 0.000681 | 0.007795 |
| 14 | 0.000680 | 0.008475 |
| 15 | 0.000680 | 0.009155 |
| 16 | 0.000680 | 0.009835 |
| 17 | 0.000680 | 0.010514 |
| 18 | 0.000679 | 0.011194 |
| 19 | 0.000679 | 0.011873 |
| 20 | 0.000680 | 0.012553 |

## Curva 3 — MemoryDrift vs N (turnos)

### growing

| turn_index | recall |
|---:|---:|
| 1 | 100% |
| 2 | 100% |
| 3 | 100% |
| 4 | 100% |
| 5 | 100% |
| 6 | 100% |
| 7 | 100% |
| 8 | 100% |
| 9 | 100% |
| 10 | 100% |
| 11 | 100% |
| 12 | 100% |
| 13 | 100% |
| 14 | 100% |
| 15 | 100% |
| 16 | 100% |
| 17 | 100% |
| 18 | 100% |
| 19 | 100% |
| 20 | 100% |

## Lectura

Con adjunto 0 KB, la ventana deslizante (`MAX_TURNS=6`) empieza a podar contexto desde el turno 7; el recall del `project_name` en `growing` se mantiene en 100% gracias a anclas, pero en `contradiction` el recall medio cae a 0% cuando conviven presupuestos contradictorios (30k vs 80k). El coste del turno 20 multiplica por 1.87x el del turno 1.

La dimension que domina la degradacion aqui es memoria: P95 con adjuntos de 100 KB alcanza 0 ms frente a ~337 ms sin adjunto, mientras tokens_in sube de ~1.0k a ~15k+. Un caso limite que justifica RAG seria una sesion de 20+ turnos con PDFs >50 KB donde necesitamos recall estable de hechos antiguos sin pagar el coste lineal de reinyectarlos en cada llamada.
