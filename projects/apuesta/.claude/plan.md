# Task #6: Filtros avanzados en match-analysis

## Situación actual
- Solo 2 filtros: competición (dropdown) y bookmaker (dropdown)
- Rango de fechas hardcodeado a 7 días (no configurable)
- No hay filtro por mercado, confianza, EV mínimo, edge mínimo, ni orden
- MARKET_LABELS desactualizado (falta OU_0_5, OU_4_5, DOUBLE_CHANCE, WIN_TO_NIL)

## Enfoque: filtrado client-side + date range al API

La API ya devuelve todas las oportunidades con metadata completa (confidence, edge, EV, market, composite_score). Los filtros avanzados serán **client-side** sobre los datos ya retornados. El date range ya es parámetro soportado por la API (`from`/`to`).

## Cambios — un solo archivo

### `apps/web/app/match-analysis/page.tsx`

1. **Nuevo estado de filtros**:
   - `dateFrom` / `dateTo` — inputs tipo date, default hoy → hoy+7d
   - `markets` — Set\<string\> con toggle per market (default: todos activos)
   - `confidences` — Set\<Confidence\> toggle HIGH/MEDIUM/LOW (default: todos)
   - `minEvPct` — number input (default 0)
   - `minEdgePct` — number input (default 0)
   - `sortBy` — dropdown: "score" | "ev" | "edge" | "stake" (default: "score")

2. **Panel de filtros colapsable** debajo del header:
   - Botón "Filtros" con icono que abre/cierra el panel
   - Fila 1: Date from + Date to + Sort by
   - Fila 2: Market checkboxes (9 mercados, chip toggles)
   - Fila 3: Confidence toggles (3 botones) + Min EV input + Min Edge input
   - Botón "Reset" para volver a defaults

3. **Lógica de filtrado** (`useMemo`):
   - Por cada match, filtrar `opportunities` por markets, confidences, minEV, minEdge
   - Recalcular `best_bet` del array filtrado
   - Ordenar matches según `sortBy` (por la mejor oportunidad de cada match)
   - Mantener matches sin oportunidades originales (insufficient_data, sin odds) visibles

4. **Stats bar actualizado**: mostrar conteos post-filtro vs totales

5. **Actualizar MARKET_LABELS** con los 4 mercados nuevos (OU_0_5, OU_4_5, DOUBLE_CHANCE, WIN_TO_NIL) y el map de `formatSelection` con HOME_DRAW, DRAW_AWAY, HOME_AWAY

## Sin cambios backend
- API ya acepta `from`/`to`
- Filtrado es 100% client-side sobre datos existentes

## Sin archivos nuevos
- Todo cabe en el page.tsx existente
