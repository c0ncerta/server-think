# Auditoría técnica — Apuesta Pro post-Fase 5

Fecha: 2026-03-07
Autor: sesión de revisión senior
Contexto: revisión completa tras cierre formal de fases 1-5 (subfases 5.1-5.9)

---

## 1. Resumen del estado actual

Apuesta Pro es una plataforma de value betting para fútbol con stack FastAPI + Next.js 14 + PostgreSQL + Docker Compose. Modela probabilidades con Poisson bivariante + rolling xG, calcula fair odds por consenso multi-bookmaker, aplica filtro compuesto multi-factor, ajusta stake por Kelly fraccional con penalizaciones de estructura, y evalúa históricamente con calibración + CLV proxy + sesgo de selección.

5 fases cerradas (~35 subfases). Backend ~7.600 líneas en servicios core, 147 tests passing, frontend con 7 vistas. Fase 5 dejó preparada la infraestructura experimental para corners/cards (discovery, gating, settlement stubs, dry-run, readiness por evidencia) sin activar picks reales.

Fuentes de datos: football-data.org, odds-api.io (ambas free tier), understat para xG (scraping), entrada manual de cuotas (winamax_es).

---

## 2. Puntos fuertes reales

### Disciplina de fases
Cada subfase tiene scope acotado, checkpoint estable, tests y build verificados. WORKLOG trazable. Raro y valioso.

### Pipeline de pricing bien pensado
La cadena model_prob → consensus_prob → blended_prob → fair_odds → mispricing → composite_score → kelly_adjusted es sólida. El blend ponderado por calidad de datos entre modelo y mercado evita tanto la soberbia del modelo como la dependencia ciega del mercado.

### Filtro compuesto con hard gates + soft scoring
Separar rechazos duros (EV negativo, divergencia modelo/consenso opuesta, calidad insuficiente) de scoring continuo es correcto. Penalización estructural para 1X2 degradado es pragmática.

### Observabilidad de ingesta
Diagnósticos versionados con catálogo estable, persistencia opcional, purga operativa. Contadores por fuente, mercado y bookmaker dan visibilidad real.

### Readiness experimental por evidencia
No habilitar corners/cards a ciegas sino requerir evidencia operativa (snapshots, dry-runs) antes de activar. Contrato configured_enabled vs enabled efectivo auditable.

### Contratos tipados end-to-end
Tipos compartidos en packages/shared/types.ts mantienen sincronía frontend-backend. Schemas Pydantic explícitos.

---

## 3. Problemas y debilidades detectadas

### 3.1 — ingest_service.py es un god class (768 líneas)
- Mezcla orquestación de providers, resolución de mapeo de equipos, tracking de 40+ métricas de diagnóstico, lógica de rate limiting, y clasificación de mercados.
- Es el archivo con más riesgo de romper algo al tocarlo.
- Archivos: `apps/api/app/services/ingest_service.py`

### 3.2 — Duplicación de lógica de obtención de odds (4 funciones)
- `get_latest_odds_pair`, `get_odds_pairs_batch`, `get_previous_odds_batch`, `get_all_odds_for_matches`
- Cada una reimplementa: filtrado por prioridad manual > API, deduplicación por seen-set, selección del más reciente.
- Riesgo funcional: corregir un bug en una y olvidar las otras tres.
- Archivos: `apps/api/app/services/valuebet_service.py`

### 3.3 — Dependencias circulares entre servicios core
- pricing_service importa de valuebet_service (`no_vig_from_two_sides`)
- Ambos importan lazy de modeling_service (`MatchProbabilities`)
- Las funciones matemáticas puras (vig removal, kelly) deberían vivir en un módulo de utilidades.
- Archivos: `pricing_service.py`, `valuebet_service.py`, `modeling_service.py`

### 3.4 — Hardcodes críticos en filter y pricing
- Pesos del composite score (0.22, 0.16, 0.14...) no están en settings
- Rangos de normalización (edge 2-12%, EV 0-25%) hardcodeados
- Tiers de book count (1→0.2, 2→0.5, 3→1.0) hardcodeados
- Impide experimentar con la sensibilidad del filtro sin tocar código
- Inconsistente con la parametrización ya hecha en fase 4
- Archivos: `filter_service.py` (líneas 147-183), `pricing_service.py` (líneas 413-441)

### 3.5 — Frontend monolítico en páginas críticas
- evaluation-reports/page.tsx: ~1.007 líneas, 8 componentes locales
- match-analysis/page.tsx: ~401 líneas, V1 y V2 coexistiendo
- Dificulta iterar en UX porque cada cambio toca un archivo gigante
- Archivos: `apps/web/app/evaluation-reports/page.tsx`, `apps/web/app/match-analysis/page.tsx`

### 3.6 — Las señales más valiosas están enterradas en la UI
- Mispricing score: solo emoji (🎯) si supera 0.3
- Penalización de estructura: solo en detalle expandible
- Quality score: texto xs
- CLV proxy: solo existe en evaluation-reports, no en vista de apuestas activas
- Un operador no puede distinguir oportunidad de alta convicción de una marginal sin hacer clic en cada fila

### 3.7 — CLV proxy limitado y potencialmente engañoso
- Se calcula como variación de odds entre snapshot de entrada y último snapshot pre-kickoff del mismo bookmaker
- No es CLV real (requiere mercado de cierre de Pinnacle o similar)
- Si se presenta como "CLV" sin calificación, puede generar falsa confianza
- Archivos: `valuebet_service.py`, `evaluation_service.py`, `apps/web/`

### 3.8 — value-bets y match-analysis: pipelines paralelos con lógica divergente
- value-bets tiene pipeline de scoring/filtrado inline (quality_score, edge_threshold_from_quality)
- No pasa por filter_service ni pricing_service del pipeline v2
- Reglas de filtrado divergen entre endpoints
- Mejoras en filtro v2 no benefician automáticamente a value-bets
- Archivos: `apps/api/app/routers/value_bets.py` (lógica inline), `filter_service.py`, `pricing_service.py`

### 3.9 — Manual odds limitado a OU 2.5 / winamax_es
- Si manual odds tiene prioridad sobre API, un operador que quiera cubrir 1X2 o BTTS manualmente no puede
- No hay UI ni endpoint que lo soporte para otros mercados

### 3.10 — No hay scheduler interno
- Purga de diagnósticos y ejecución periódica depende de cron externo
- En Docker Compose un contenedor que se reinicia pierde el crontab

---

## 4. Mejoras recomendadas ordenadas por impacto

| # | Mejora | Impacto | Esfuerzo |
|---|--------|---------|----------|
| 1 | Unificar pipeline: que value-bets use pricing_service + filter_service | Consistencia de señales, mantenimiento | Medio |
| 2 | Rediseñar jerarquía visual de match-analysis con scorecard por partido | Usabilidad directa en decisiones | Medio |
| 3 | Extraer OddsRepository único (eliminar 4 funciones duplicadas) | Eliminar riesgo de divergencia | Bajo |
| 4 | Mover funciones puras (vig removal, kelly) a common/math.py | Romper dependencias circulares | Bajo |
| 5 | Mover pesos de composite score + normalización a settings | Capacidad de experimentar sin deploy | Bajo |
| 6 | Partir evaluation-reports y match-analysis en componentes | Mantenibilidad frontend | Bajo |
| 7 | Añadir resumen ejecutivo ("top pick") en vistas de apuestas | UX: responder "¿qué hago?" en 3 segundos | Bajo |
| 8 | Cualificar CLV proxy en UI y reportes | Evitar sobreconfianza en evaluación | Bajo |
| 9 | Partir ingest_service en MatchIngestor + OddsIngestor + DiagnosticsCollector | Reducir riesgo de god class | Medio |
| 10 | Ampliar manual odds a 1X2/BTTS | Cubrir gap funcional real | Medio |

---

## 5. Qué haría ahora y qué no tocaría

### Haría ahora (Fase 6 — Consolidación)

- Extraer `common/math.py` con `no_vig_from_two_sides`, `no_vig_multiway`, `fractional_kelly`, `MatchProbabilities`. Refactor seguro, cero cambio de comportamiento, rompe imports circulares.
- Crear `OddsRepository` consolidando las 4 variantes de fetching. Mismo comportamiento, un solo lugar.
- Mover pesos del composite score a settings con valores actuales como defaults.
- Partir evaluation-reports/page.tsx en 4-5 archivos de componentes.
- Añadir banner resumen ejecutivo en value-bets y match-analysis.
- Cualificar "CLV" → "CLV proxy (bookmaker)" en types y UI.

### No tocaría todavía

- Modelo estadístico (Poisson bivariante está bien para el nivel de datos disponible)
- Pipeline experimental corners/cards (infraestructura lista, pero sin datos de modelado fiables)
- Arquitectura event-driven ni Redis (volumen actual no lo justifica)
- Sistema de diagnósticos de ingesta (funciona, versionado, inversión ya hecha)
- Esquema de DB ni migraciones existentes

---

## 6. Propuesta de Fase 6 — Consolidación

Objetivo: limpiar deuda técnica crítica, unificar pipelines, mejorar usabilidad. Sin features nuevas.
Scope estimado: 2-3 semanas.

### Subfases sugeridas

- **6.1** — Extraer `common/math.py` y romper dependencias circulares
- **6.2** — Crear `OddsRepository` y migrar las 4 funciones de fetching
- **6.3** — Hacer que value-bets use pricing_service + filter_service (unificar pipeline)
- **6.4** — Mover pesos de composite score + rangos de normalización a settings
- **6.5** — Partir evaluation-reports y match-analysis en componentes
- **6.6** — Añadir resumen ejecutivo ("top pick") en vistas de apuestas
- **6.7** — Cualificar CLV proxy en UI y reportes como "CLV proxy (mismo bookmaker)"
- **6.8** — Tests de regresión end-to-end para verificar que el refactor no cambió outputs

### Qué NO entra en Fase 6
- Corners/cards (se mantiene en modo observabilidad)
- Cambios de modelo estadístico
- Nuevos providers o APIs de pago
- Scheduler interno
- Partir ingest_service (puede esperar a fase 7 cuando haya más cobertura de tests)

---

## 7. Cambios concretos clasificados

### Quick wins (1-2 horas cada uno)
- Mover `no_vig_from_two_sides`, `fractional_kelly`, `MatchProbabilities` a `common/math.py`
- Mover pesos de composite score a settings con defaults actuales
- Cualificar label "CLV" → "CLV proxy (bookmaker)" en shared types y UI
- Añadir banner resumen con count de oportunidades y "best pick" en value-bets
- Partir evaluation-reports en archivos separados de componentes

### Mejoras medias (medio día a un día cada una)
- Crear OddsRepository consolidando las 4 variantes
- Refactorizar value-bets para usar pricing_service + filter_service
- Rediseñar tabla de match-analysis v2 con scorecard visible (mercado + prob + odds + confianza en una sola línea, detalles en accordion)
- Separar V1 y V2 de match-analysis en archivos o tabs distintos

### Cambios que requieren cuidado
- Partir ingest_service (768 LOC) en sub-servicios — archivo más acoplado, requiere tests de regresión
- Ampliar manual odds a 1X2/BTTS — cambios de schema, endpoint y UI
- Optimizar queries de odds con window functions SQL — cambia patrón de acceso a datos

---

## 8. Riesgos de seguir creciendo sin corregir

### Divergencia de pipelines (ALTO)
Si añades mercados o ajustas filtros, hay que hacerlo en dos sitios (value-bets inline + match-analysis v2 pipeline). Se desincronizarán y darán resultados contradictorios entre vistas.

### Fragilidad del ingest_service (ALTO)
Cualquier cambio futuro que toque ingesta pasa por 768 líneas que mezclan 3 responsabilidades. Riesgo de regresión alto.

### Fatiga de UI (MEDIO-ALTO)
Un operador que no puede distinguir en 3 segundos "¿cuál es la apuesta que debo tomar?" va a ignorar señales buenas por ruido visual. La calidad de decisión depende de que el frontend comunique bien lo que el backend calcula.

### Sobreconfianza en CLV proxy (MEDIO)
Si el sistema reporta CLV positivo pero es solo variación intra-bookmaker pre-kickoff, un operador puede creer que "gana al mercado" cuando solo mide ruido. Puede llevar a escalar stakes prematuramente.

### Deuda de tests (MEDIO)
147 tests unitarios para ~7.600 líneas → cobertura estimada 45-60%. Paths de fallback, edge cases de mapeo, lógica de diagnósticos probablemente no cubiertos. Refactor sin cobertura suficiente es arriesgado.

### Lock-in en free tiers (BAJO a corto plazo)
football-data.org y odds-api.io free tier son rate-limited. Si crece a más competiciones o frecuencia de refresh, chocará con límites. No es problema hoy pero es un techo.

---

## Notas finales

El proyecto está bien construido para su tamaño y contexto. La base es sólida, las fases están bien cerradas, las decisiones técnicas son pragmáticas. Los problemas principales no son de arquitectura rota sino de consolidación: limpiar duplicación, unificar pipelines, y hacer que el frontend transmita mejor lo que el backend ya calcula bien.

La Fase 6 debería ser de limpieza y usabilidad antes de añadir nada nuevo.
