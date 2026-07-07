# Fase 6 — Consolidación — Changelog

## Subfase 6.1 — Extraer common.py y romper dependencias circulares

Fecha: 2026-03-07
Estado: Cerrada

### Objetivo
Mover funciones puras de matemáticas y tipos de datos compartidos a un módulo central (`common.py`) para eliminar las dependencias circulares entre `pricing_service`, `valuebet_service` y `modeling_service`.

### Archivos creados
- `apps/api/app/services/common.py` — nuevo módulo con:
  - `MatchProbabilities` (dataclass)
  - `OUProbs` (dataclass)
  - `no_vig_from_two_sides()` — vig removal 2-way
  - `no_vig_multiway()` — vig removal N-way (antes `_compute_no_vig_multiway_probs` solo en pricing)
  - `compute_ev()` — expected value
  - `fractional_kelly()` — Kelly fraccional con cap
  - `choose_side()` — selección de lado en mercado 2-way
  - `poisson_pmf()` — PMF de Poisson (antes `_poisson_pmf` privada en modeling)

### Archivos modificados
- `apps/api/app/services/valuebet_service.py`
  - Eliminadas definiciones locales de `no_vig_from_two_sides`, `compute_ev`, `fractional_kelly`, `choose_side`
  - Añadido import + re-export desde `common.py` para backward compatibility
  - Eliminado lazy import de `MatchProbabilities` desde `modeling_service`
- `apps/api/app/services/pricing_service.py`
  - Import de `no_vig_from_two_sides` ahora viene de `common.py` (antes de `valuebet_service`)
  - Import de `MatchProbabilities` ahora viene de `common.py` (antes lazy desde `modeling_service`)
  - Eliminado lazy import dentro de `compute_all_pricing_for_match`
- `apps/api/app/services/risk_service.py`
  - Import de `fractional_kelly` ahora viene de `common.py` (antes de `valuebet_service`)
- `apps/api/app/services/modeling_service.py`
  - `MatchProbabilities` y `OUProbs` ahora se importan de `common.py` y se re-exportan
  - `_poisson_pmf` ahora es alias de `poisson_pmf` de `common.py`
  - Eliminadas definiciones locales duplicadas de las 3 clases/funciones
- `apps/api/app/services/models/base.py`
  - TYPE_CHECKING import de `MatchProbabilities` ahora apunta a `common` (antes `modeling_service`)
- `apps/api/app/services/models/poisson_model.py`
  - Import de `MatchProbabilities` ahora viene de `common.py`
- `apps/api/app/services/models/dixon_coles_model.py`
  - Imports de `MatchProbabilities`, `OUProbs`, `_poisson_pmf` ahora vienen de `common.py`

### Dependencias circulares eliminadas
- `pricing_service` → `valuebet_service` (por `no_vig_from_two_sides`): **ELIMINADA**
- `pricing_service` → `modeling_service` (lazy, por `MatchProbabilities`): **ELIMINADA**
- `valuebet_service` → `modeling_service` (lazy, por `MatchProbabilities`): **ELIMINADA**
- `dixon_coles_model` → `modeling_service` (por `MatchProbabilities`, `OUProbs`, `_poisson_pmf`): **ELIMINADA**

### Backward compatibility
- Todos los re-exports mantienen las interfaces públicas existentes
- Los imports existentes desde `valuebet_service` y `modeling_service` siguen funcionando
- Los tests existentes no necesitan cambios
- Cero cambio de comportamiento funcional

### Validación
- `common.py` importa y ejecuta correctamente todas las funciones
- Verificación numérica de `no_vig_from_two_sides`, `no_vig_multiway`, `compute_ev`, `fractional_kelly`, `choose_side`, `poisson_pmf`
- No quedan lazy imports "avoid circular" en servicios core (solo en `models/registry.py` que es un patrón factory esperado)
- Nota: tests completos con pytest pendientes de ejecutar en entorno del usuario (sandbox no tiene SQLAlchemy/pytest)

---

## Subfase 6.2 — Crear OddsRepository unificado

Fecha: 2026-03-07
Estado: Cerrada

### Objetivo
Consolidar las 4 funciones duplicadas de fetching de odds en un único repositorio con lógica centralizada de manual-priority.

### Archivos creados
- `apps/api/app/services/odds_repository.py` (268 líneas) — nuevo módulo con:
  - `OddsPair` dataclass (canónica)
  - `OddsRepository` clase con:
    - `get_ou_pairs_batch()` — reemplaza `get_odds_pairs_batch` + `get_latest_odds_pair`
    - `get_previous_odds_batch()` — reemplaza `get_previous_odds_batch`
    - `get_all_latest_odds()` — reemplaza `get_all_odds_for_matches`
    - `get_ou_pair()` — reemplaza `get_latest_odds_pair`
  - Helpers internos consolidados:
    - `_latest_manual_by_key()` — query manual unificado
    - `_latest_snapshot_by_key()` — query API unificado
    - `_pair_captured_at()` — timestamp conservador

### Archivos modificados
- `apps/api/app/services/valuebet_service.py`
  - Eliminadas 4 funciones de fetching completas (~230 líneas)
  - Eliminados 2 helpers privados (`_latest_odds_snapshot_pair`, `_latest_odds_manual_pair`)
  - Las 4 funciones públicas ahora son thin wrappers que delegan a `OddsRepository`
  - `valuebet_service.py` pasó de 614 a 388 líneas (37% reducción)

### Mejoras respecto al código anterior
- **Una sola implementación** de la lógica manual > API priority
- **Una sola implementación** del patrón seen-set de deduplicación
- **Queries reutilizables** entre métodos (mismo helper para manual/snapshot)
- Si se detecta un bug en el fetching, se corrige en un solo sitio

### Backward compatibility
- Las 4 funciones públicas en `valuebet_service` siguen existiendo con las mismas firmas
- Los routers y tests que importan desde `valuebet_service` no necesitan cambios
- `OddsPair` se mantiene como dataclass en ambos módulos (valuebet re-usa el propio)

### Validación
- Verificación estática de imports y firmas
- Nota: tests completos con pytest pendientes de ejecutar en entorno del usuario
