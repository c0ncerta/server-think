# Auditoría técnica extendida — Apuesta Pro post-Fase 5 (v2)

Fecha: 2026-03-07
Autor: sesión de revisión senior — segunda pasada
Contexto: extensión de AUDIT_POST_FASE5.md con análisis de seguridad, resiliencia, tests, deployment, frontend y solidez matemática

---

## 0. Relación con la auditoría v1

La v1 cubre: estado general, puntos fuertes, 10 debilidades (god class, duplicación, hardcodes, frontend monolítico, CLV proxy, pipelines divergentes), propuesta de Fase 6 con 8 subfases.

Esta v2 profundiza en 6 áreas no cubiertas o superficialmente tratadas en v1:
1. Seguridad y secretos
2. Resiliencia de providers y error handling
3. Cobertura real de tests y gaps
4. Deployment, Docker y operaciones
5. Frontend: fetching, UX, accesibilidad
6. Solidez matemática/estadística del modelado y evaluación

---

## 9. Seguridad y gestión de secretos

### 9.1 — Credenciales reales en .env.example (CRÍTICO)

`.env.example` contiene tokens reales de football-data.org y odds-api.io en texto plano. Está commiteado en git. Cualquier persona con acceso al repo tiene acceso a las API keys.

**Archivos:** `.env.example`

**Acción:** Rotar tokens inmediatamente. Reemplazar por placeholders (`your-token-here`). Añadir `.env` a `.gitignore` (ya está pero las keys están en el example).

### 9.2 — ADMIN_API_KEY vacío por defecto

`settings.py` define `ADMIN_API_KEY: str = ''`. Si no se configura en producción, los endpoints admin (refresh, purge, evaluación) quedan desprotegidos.

**Archivos:** `apps/api/app/core/settings.py`, `apps/api/app/routers/admin.py`

**Acción:** Fallar al arrancar si `ADMIN_API_KEY` está vacío. Validar en startup con `@validator`.

### 9.3 — Health check no verifica base de datos

`/health` siempre retorna `{"status": "ok"}` sin verificar conectividad a PostgreSQL. Si la DB cae, el health check sigue reportando ok.

**Archivos:** `apps/api/app/routers/health.py`

**Acción:** Añadir `SELECT 1` a PostgreSQL en el health check. Retornar `503` si falla.

### 9.4 — Contenedores corren como root

Ni el Dockerfile de API ni el de web crean un usuario no-root. Los procesos corren como root dentro del contenedor.

**Archivos:** `apps/api/Dockerfile`, `apps/web/Dockerfile`

### 9.5 — CORS permisivo en métodos y headers

```python
allow_methods=['*'],
allow_headers=['*'],
```

Aceptable en desarrollo pero no en producción. Debería restringirse a `GET, POST, OPTIONS` y headers específicos.

**Archivos:** `apps/api/app/main.py`

### 9.6 — Validación de inputs adecuada

Aspecto positivo: Pydantic schemas con `extra='forbid'`, enums tipados (`CompetitionCode`, `MarketKey`), rangos validados (`Field(ge=2000, le=2100)` para season), validación lógica en endpoints (`from < to`).

No se detectaron vulnerabilidades de SQL injection — SQLAlchemy parametriza todas las queries.

---

## 10. Resiliencia de providers y error handling

### 10.1 — Retry con exponential backoff (bien implementado)

Los tres providers (football-data, odds-api, understat) implementan retry con backoff exponencial: `sleep(base_delay * 2^attempt)`. Max retries configurable (`PROVIDER_HTTP_MAX_RETRIES = 2`). Timeout configurable (`REQUEST_TIMEOUT_SECONDS = 20.0`).

**Archivos:** `apps/api/app/providers/football_data_provider.py`, `odds_api_io_provider.py`, `understat_provider.py`

### 10.2 — Rate limiting thread-safe

`RateLimiter` con `threading.Lock` y `time.monotonic()`. Un limiter por provider, intervalo configurable (`PROVIDER_RATE_LIMIT_SECONDS = 1.0`).

**Archivos:** `apps/api/app/core/rate_limiter.py`, `apps/api/app/dependencies.py`

### 10.3 — Sin circuit breaker (debilidad)

No hay circuit breaker pattern. Si un provider está caído, se agotan los reintentos en cada llamada individual sin "aprender" que el servicio no responde.

El flag `rate_limited` en `OddsApiIOProvider` es lo más cercano: una vez activado por 429, retorna `None` sin llamar. Pero **nunca se resetea automáticamente** — requiere reiniciar el proceso o llamar manualmente.

**Impacto:** Si odds-api devuelve 429 a mitad de un refresh, el flag se activa y nunca se recupera sin restart.

**Acción recomendada:** Implementar auto-reset con TTL (ej: 5 minutos) o half-open state.

### 10.4 — UnderstatProvider sin timeout explícito

`UnderstatClient()` se instancia sin pasar timeout. Si understat.com no responde, la llamada puede bloquearse indefinidamente.

Además, captura `Exception` genérico sin diferenciar errores retryables de no-retryables.

**Archivos:** `apps/api/app/providers/understat_provider.py`

### 10.5 — Sin jitter en backoff

Los tres providers usan `2^attempt * base_delay` sin jitter. Si múltiples requests fallan simultáneamente, reintentarán al mismo tiempo (thundering herd).

**Acción:** Añadir jitter: `delay * (0.5 + random() * 0.5)`.

### 10.6 — Sin middleware global de error handling

No hay exception handler middleware en FastAPI. Los errores no capturados por routers generan 500 con stack trace en logs pero sin respuesta estructurada al cliente.

**Archivos:** `apps/api/app/main.py`

### 10.7 — Sistema de warnings granular (punto fuerte)

Cada provider acumula warnings con contexto (`provider=X code=Y scope=Z`), consumidos por `IngestService` y devueltos en `RefreshResponse`. Bueno para observabilidad operativa.

---

## 11. Cobertura de tests — análisis de gaps

### 11.1 — Estadísticas globales

| Métrica | Valor |
|---------|-------|
| Archivos de test | 14 |
| Test functions totales | 148 |
| Líneas de test | ~2.550 |
| Líneas de código en servicios | ~4.800 |
| Ratio test/code | ~0.53 |

### 11.2 — Cobertura por componente

| Componente | Tests | Funciones | Estado |
|------------|-------|-----------|--------|
| valuebet_service | 32 | ✅ Buena | Servicio más testeado |
| pricing_service | 18 | ✅ Buena | Cubre escenarios principales |
| evaluation_service | 16 | ✅ Buena | Calibración, CLV, settlement |
| filter_service | 14 | ✅ Buena | Hard gates + scoring |
| dixon_coles | 13 | ✅ Buena | Tau, rho, predict |
| risk_service | 12 | ✅ Buena | Kelly, caps, correlation |
| admin router | 11 | ✅ Buena | Refresh, diagnostics |
| ingest_service (diag) | 10 | ⚠️ Parcial | Solo diagnósticos, no ingesta |
| ingest_observability | 5 | ⚠️ Mínima | Purge, listing |
| value_bets router | 5 | ⚠️ Mínima | Solo helpers privados |
| market_catalog | 4 | ⚠️ Mínima | Readiness gates |
| data_quality | 4 | ⚠️ Mínima | Score + feature quality |
| provider_resilience | 3 | ⚠️ Mínima | Solo retry behavior |

### 11.3 — Componentes SIN tests dedicados

| Componente | Líneas | Riesgo |
|------------|--------|--------|
| **modeling_service.py** | 518 | ALTO — motor de probabilidades sin tests propios |
| **odds_repository.py** | 268 | ALTO — acceso a datos de odds, lógica de prioridad manual/API |
| **mapping_service.py** | 156 | MEDIO — resolución de equipos |
| **common.py** | 134 | BAJO — funciones puras, pero sin verificación unitaria |

### 11.4 — Routers SIN tests de endpoint

| Router | Complejidad |
|--------|-------------|
| match_analysis.py | Alta — pipeline V1 completo |
| match_analysis_v2.py | Alta — pipeline V2 con pricing + filter |
| calendar.py | Baja |
| health.py | Trivial |
| team_map.py | Baja |
| manual_odds.py | Media |

**6 de 8 routers no tienen tests de endpoint.** Solo admin y value_bets (parcial) están cubiertos.

### 11.5 — Sin conftest.py

No hay fixtures compartidas. Cada archivo de test define sus propios helpers (`_make_quality()`, `_make_odds_info()`, etc.), duplicando código entre tests.

### 11.6 — Sin tests de integración

No hay tests que prueben el flujo completo: match → modeling → pricing → filter → evaluation. Cada servicio se testa en aislamiento con mocks manuales.

**Riesgo:** Un cambio en el contrato entre servicios puede no detectarse hasta producción.

---

## 12. Deployment y operaciones

### 12.1 — Docker Compose funcional pero básico

- ✅ PostgreSQL con health check (`pg_isready`, 5s intervalo, 20 retries)
- ✅ API depende de Postgres con `condition: service_healthy`
- ✅ Volume persistente `pgdata`
- ✅ Migraciones Alembic automáticas al arrancar (`alembic upgrade head`)
- ❌ Sin restart policies (`restart: unless-stopped` no configurado)
- ❌ Sin health checks en contenedores API/web (solo en Postgres)
- ❌ Sin resource limits (memory, CPU)

**Archivos:** `docker-compose.yml`

### 12.2 — Sin backups de base de datos

No hay scripts de backup, ni pg_dump automatizado, ni snapshots, ni restore procedures. El volumen Docker `pgdata` es el único almacenamiento.

Si el host falla o el volumen se corrompe, se pierden todos los datos.

### 12.3 — Sin CI/CD

No hay `.github/workflows/`, ni Makefile, ni scripts de deployment. Todo es manual: `docker compose up --build`.

No hay:
- Ejecución automática de tests en push/PR
- Build de imágenes en registry
- Deploy automatizado a staging/producción
- Versionado de releases

### 12.4 — Logging básico

- Python `logging.getLogger(__name__)` estándar
- Sin formato JSON estructurado (difícil de parsear en producción)
- Sin rotación de logs (asume stdout capturado por Docker)
- Sin request/response logging middleware
- Sin correlation IDs para trazabilidad

### 12.5 — Sin monitoring ni métricas

No hay Prometheus, Datadog, ni similar. No hay métricas de latencia, throughput, error rate, ni alertas.

### 12.6 — pytest incluido en dependencias de producción

`requirements.txt` incluye `pytest==8.4.2`. Debería estar en `requirements-dev.txt` separado.

---

## 13. Frontend — análisis extendido

### 13.1 — Stack y data fetching (puntos fuertes)

- Next.js 14 (App Router), React 18, TypeScript 5.8
- **React Query** (`@tanstack/react-query 5.66`) bien configurado: `staleTime: 30s`, refetch cada 5 min, cache invalidation post-refresh
- Wrapper `apiFetch<T>()` tipado para todas las llamadas API
- Tipos compartidos en `packages/shared/types.ts` (394 líneas, 30+ interfaces)
- Error boundary con UI fallback y botón de retry

**Archivos:** `apps/web/app/providers.tsx`, `apps/web/lib/api.ts`, `packages/shared/types.ts`

### 13.2 — Todas las páginas son client components

Todas las páginas usan `"use client"` con `useQuery()`. No hay Server Components, no hay SSR, no hay ISR. Toda la renderización es client-side.

Para una app operativa interna esto es aceptable, pero impide SEO y aumenta TTI (Time to Interactive).

### 13.3 — Sin tests frontend

0 archivos de test. Sin Jest, sin Vitest, sin Testing Library. Sin configuración en `package.json`.

### 13.4 — Loading states básicos

Solo texto `"Cargando..."` con `animate-pulse`. Sin skeleton screens, sin spinners, sin Suspense boundaries. La experiencia de carga es funcional pero no pulida.

### 13.5 — Responsive mínimo

- AppShell: sidebar visible en `lg:` (desktop), oculto en mobile
- Tablas con `overflow-x-auto` (scroll horizontal en mobile)
- Sin breakpoints específicos para mobile en tablas de datos
- No hay mobile navigation (hamburger menu, bottom nav)

Aceptable para uso en desktop. Inutilizable en móvil para operación real.

### 13.6 — Accesibilidad limitada

- Sin ARIA labels adicionales en controles interactivos
- Sin skip-to-content link
- Sin manejo de focus management post-navigation
- Colores de contraste probablemente ok (tema oscuro con verdes/blancos brillantes)

### 13.7 — Imágenes sin optimización

Usa `<img>` nativo en lugar de `<Image>` de Next.js para escudos de equipos. Pierde lazy loading optimizado, formatos modernos (WebP/AVIF), y responsive sizing.

### 13.8 — Componentes escasos

Solo 3 componentes reutilizables (`AppShell`, `BetCard`, `ErrorBoundary`). Las 7 páginas contienen componentes inline y lógica de presentación mezclada. Esto refuerza el hallazgo v1 §3.5 (frontend monolítico).

---

## 14. Solidez matemática del modelado

### 14.1 — Modelo Poisson bivariante independiente (motor por defecto)

**Implementación correcta:**
- `compute_score_matrix()` calcula P(home=i, away=j) = P_poisson(i, λ_h) × P_poisson(j, λ_a)
- Truncamiento en MAX_GOALS=10 (masa perdida negligible para λ < 4.0)
- `poisson_pmf()` matemáticamente correcto

**Lambda computation:**
```
λ_home = max(0.1, (home_xgf + away_xga) / 2) × home_adv
λ_away = max(0.1, (away_xgf + home_xga) / 2) / home_adv
```

Correcto en estructura. `home_adv = 1.05` es razonable (5% multiplicativo).

**Archivos:** `apps/api/app/services/modeling_service.py`

### 14.2 — Rolling xG con EMA (revisar implementación)

```python
def _ema(values: list[float], period: int) -> float:
    alpha = 2 / (period + 1)
    acc = values[0]
    for value in values[1:]:
        acc = alpha * value + (1 - alpha) * acc
    return acc
```

La implementación es técnicamente correcta como EMA estándar (inicializa con primer valor, itera forward). Con `period=8` y `alpha=2/9≈0.222`, el último valor tiene mayor peso (~22%) y el primero el menor.

**Observación:** Con solo 8 valores, la EMA es sensible al valor inicial (`values[0]`). Si el primer partido tuvo xG atípico, contamina toda la media. Una alternativa sería inicializar con SMA de los primeros 3-4 valores.

**Archivos:** `apps/api/app/services/modeling_service.py`

### 14.3 — Dixon-Coles: estimación de rho potencialmente problemática (ALTO)

El modelo Dixon-Coles ajusta la independencia Poisson con un factor τ(i,j) para scores bajos (0-0, 1-0, 0-1, 1-1). El parámetro ρ controla la correlación.

**Problema:** `estimate_rho()` usa una heurística en vez de MLE:

```python
if lambda_total < 2.5:
    rho = low_scoring_bias * (2.5 - lambda_total)   # ρ positivo → reduce P(0-0)
elif lambda_total < 3.5:
    rho = -low_scoring_bias * (lambda_total - 2.5) * 0.3  # ρ negativo → ¡aumenta P(0-0)!
```

Para λ_total > 2.5, ρ se vuelve negativo, lo que **aumenta** P(0-0). Esto es contraintuitivo: más goles esperados debería reducir, no aumentar, la probabilidad de 0-0.

En Dixon & Coles (1997), ρ se estima por MLE sobre datos históricos, no por heurística.

**Impacto práctico:** Limitado porque Poisson es el modelo por defecto (`MODEL_NAME = 'poisson'`). Dixon-Coles es alternativa opt-in. Pero si se activa, las probabilidades de scores bajos estarán distorsionadas para partidos con λ > 2.5.

**Acción:** Validar empíricamente contra datos históricos. Considerar MLE para ρ o al menos documentar que la heurística es aproximación.

**Archivos:** `apps/api/app/services/models/dixon_coles_model.py`

### 14.4 — Shrinkage aplica mismo prior a ofensiva y defensiva

```python
half_avg = league_avg_xg / 2.0
xgf_roll = w_team * form.xgf_roll + w_league * half_avg
xga_roll = w_team * form.xga_roll + w_league * half_avg
```

Un equipo con xgf=2.0 (ataque fuerte) y xga=0.8 (defensa fuerte) se "encoge" hacia 1.25 en ambas dimensiones. El shrinkage destruye la asimetría ofensiva/defensiva.

**Mejor:** Calcular `league_avg_xgf` y `league_avg_xga` por separado y usar cada uno como prior correspondiente.

**Archivos:** `apps/api/app/services/modeling_service.py`

### 14.5 — Fallback de liga asume simetría perfecta

Cuando un equipo no tiene datos:
```python
fallback = TeamForm(xgf_roll=league_total / 2, xga_roll=league_total / 2, sample_size=0)
```

Asume que el equipo desconocido es exactamente promedio tanto en ataque como en defensa. Razonable como último recurso pero impreciso.

### 14.6 — CLV proxy vs CLV real (refuerza v1 §3.7)

```python
clv_proxy = (entry_odds / closing_odds - 1) * 100
```

Compara cuotas de entrada vs cierre **del mismo bookmaker**. No es CLV real (requiere closing de mercado eficiente como Pinnacle). Si un bookmaker ajusta odds por razones internas (liability), el "CLV proxy" puede ser ruido puro.

### 14.7 — Evaluación de calibración (bien implementada)

- Brier score correcto: `Σ(p - o)² / n`
- ECE (Expected Calibration Error) con binning configurable
- Calibración agrupada por segmento (competición, mercado, confianza)
- Comparación filtered vs all para detectar sesgo de selección

**Falta:** Brier score baseline (ej: 0.25 para predicción constante p=0.5) para dar contexto a las métricas.

### 14.8 — Risk service: factor de correlación cuestionable

```python
correlation_factor = 1.0 / math.sqrt(same_match_pick_count)
```

Si hay 4 picks en el mismo partido, cada stake se reduce a 50%. Asume correlación total entre picks del mismo match, reducida por diversificación.

**Problema:** Picks de mercados diferentes en el mismo partido (ej: OU 2.5 Over + BTTS Yes) pueden tener correlación parcial (~0.4-0.6), no total (1.0). El factor sqrt(n) es una aproximación gruesa.

---

## 15. Resumen de hallazgos nuevos por severidad

### 🔴 Críticos

| # | Hallazgo | Sección |
|---|----------|---------|
| 1 | Credenciales reales en `.env.example` (commiteado en git) | §9.1 |
| 2 | `ADMIN_API_KEY` vacío por defecto — endpoints admin desprotegidos | §9.2 |
| 3 | Sin backups de base de datos | §12.2 |

### 🟠 Altos

| # | Hallazgo | Sección |
|---|----------|---------|
| 4 | Health check no verifica BD | §9.3 |
| 5 | Rate limit flag nunca se auto-resetea | §10.3 |
| 6 | UnderstatProvider sin timeout | §10.4 |
| 7 | Dixon-Coles rho: heurística potencialmente invertida para λ > 2.5 | §14.3 |
| 8 | Shrinkage aplica mismo prior a xgf y xga | §14.4 |
| 9 | modeling_service (518 LOC) sin tests dedicados | §11.3 |
| 10 | odds_repository (268 LOC) sin tests | §11.3 |
| 11 | 6 de 8 routers sin tests de endpoint | §11.4 |

### 🟡 Medios

| # | Hallazgo | Sección |
|---|----------|---------|
| 12 | Sin CI/CD — tests no corren automáticamente | §12.3 |
| 13 | Sin tests de integración | §11.6 |
| 14 | Sin circuit breaker en providers | §10.3 |
| 15 | Sin jitter en exponential backoff | §10.5 |
| 16 | Frontend: 0 tests | §13.3 |
| 17 | Frontend: sin componentes reutilizables (3 de ~20 UI blocks) | §13.8 |
| 18 | Contenedores como root | §9.4 |
| 19 | CORS permisivo en métodos/headers | §9.5 |
| 20 | Logging sin estructura JSON | §12.4 |

### 🟢 Bajos

| # | Hallazgo | Sección |
|---|----------|---------|
| 21 | pytest en requirements de producción | §12.6 |
| 22 | Frontend: sin skeleton screens | §13.4 |
| 23 | Frontend: responsive mínimo (inutilizable en móvil) | §13.5 |
| 24 | EMA sensible a valor inicial con ventana corta | §14.2 |
| 25 | Brier score sin baseline para contexto | §14.7 |
| 26 | Sin conftest.py — helpers duplicados en tests | §11.5 |

---

## 16. Actualización de la propuesta de Fase 6

### Añadir a Fase 6 (acciones inmediatas, bajo riesgo)

- **6.0** — Rotar API keys, eliminar credenciales de `.env.example`, validar `ADMIN_API_KEY` no vacío al arrancar
- **6.1** — Health check con verificación de BD (`SELECT 1`)
- **6.2** — Auto-reset de `rate_limited` con TTL (5 min)
- **6.3** — Timeout explícito en UnderstatProvider
- **6.4** — Restart policies en docker-compose (`restart: unless-stopped`)
- **6.9** — conftest.py con fixtures compartidas para tests

### Considerar para Fase 6 si hay tiempo

- Separar shrinkage con priors ofensivo/defensivo independientes
- Añadir tests para modeling_service y odds_repository
- Structured JSON logging

### Mantener para Fase 7+

- CI/CD (GitHub Actions)
- Backups automatizados de BD
- Circuit breaker pattern
- Tests de integración end-to-end
- Componentización frontend
- Validación empírica de Dixon-Coles rho
- Tests frontend
- Mobile responsive

---

## 17. Métricas de la auditoría

| Dimensión | Estado | Nota |
|-----------|--------|------|
| Seguridad de secretos | 🔴 | Keys reales expuestas |
| Validación de inputs | 🟢 | Pydantic strict, SQLAlchemy parametrizado |
| Resiliencia de providers | 🟡 | Retry bueno, falta circuit breaker |
| Cobertura de tests | 🟡 | 148 tests, gaps en routers y modelado |
| Deployment | 🔴 | Sin backups, sin CI/CD, sin monitoring |
| Frontend UX | 🟡 | Funcional, sin polish ni mobile |
| Solidez matemática | 🟡 | Motor Poisson correcto, Dixon-Coles cuestionable |
| Observabilidad | 🟢 | Diagnósticos de ingesta buenos, logging básico |
| Arquitectura general | 🟢 | Sólida para el tamaño del proyecto |

---

## 18. Notas finales

La v1 identificó correctamente los problemas de consolidación (pipelines divergentes, duplicación, hardcodes). Esta v2 revela que los riesgos más inmediatos son **operacionales** (secretos expuestos, sin backups) y **de cobertura** (servicios críticos sin tests). Los problemas matemáticos del Dixon-Coles son reales pero de impacto limitado porque el modelo por defecto es Poisson.

Prioridad absoluta: rotar credenciales y proteger admin. Después, tests para modeling_service y odds_repository. El resto puede esperar a la Fase 6 propuesta en v1, extendida con los ítems §16.
