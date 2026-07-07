# UI Redesign Changelog — Apuesta Pro

**Fecha**: 2026-03-09
**Scope**: Frontend only (`apps/web`). Backend sin cambios.

---

## Resumen Ejecutivo

Rediseño total de la interfaz de Apuesta Pro para cumplir estándares de usabilidad de industria. Se creó un design system completo con componentes reutilizables, se rediseñó la navegación con iconos y agrupación, se añadió responsive mobile, y se implementó un sistema de Bet Slip con confirmación de apuestas.

---

## Auditoría de Usabilidad — 18 Problemas Resueltos

### Críticos (5)
1. **Sin responsive mobile** → Sidebar collapse con hamburger menu + overlay
2. **Texto por debajo de mínimo legible** → Mínimo 12px en todo el app (eliminados text-[10px], text-[11px])
3. **Sin estados de carga skeleton** → SkeletonCard, SkeletonTable, SkeletonCalendar en todas las páginas
4. **Inputs sin focus states** → Focus ring accent con ring-offset en todos los inputs
5. **Sin confirmación de acciones** → Modal de confirmación en Refresh y en Bet Slip

### Importantes (8)
6. **Navegación sin iconos** → 21 SVG icons inline en `components/icons.tsx`
7. **Sin agrupación de nav** → Grupos "Operativo" y "Admin" con separador visual
8. **Una sola color accent** → Paleta ampliada: accent, secondary, warning, danger + hover variants
9. **Tablas sin hover/zebra** → Clase `table-row-hover` en todas las tablas
10. **Tooltips solo en hover** → Badges y labels reemplazan tooltips donde necesario
11. **Sin breadcrumbs** → Breadcrumb en header (Home > Sección actual)
12. **Sin notificaciones toast** → ToastProvider con auto-dismiss, 4 tipos (success/error/warning/info)
13. **Select dropdowns sin estilo** → Componente Select con custom chevron y styling consistente

### Polish (5)
14. **Sin animaciones** → fadeIn, slideInRight, slideInUp, toastIn, skeleton keyframes
15. **Sin empty states** → EmptyState component con icono + mensaje + CTA
16. **Background gradient sutil** → Gradiente refinado con mayor diferenciación
17. **Cards sin depth** → Box-shadow glow, card-hover, float + backdrop-blur
18. **Botones inconsistentes** → Button component con 4 variantes y 3 tamaños

---

## Archivos Creados (16)

### Design System (`components/ui/`)
| Archivo | Descripción |
|---------|-------------|
| `Button.tsx` | 4 variantes (primary/secondary/ghost/danger), 3 tamaños, loading state, icon slot |
| `Badge.tsx` | 5 variantes (success/warning/danger/info/neutral), dot indicator opcional |
| `Card.tsx` | Card + CardHeader + CardTitle, hover, padding sizes, accent/warning/danger variants |
| `Skeleton.tsx` | Base Skeleton + SkeletonCard + SkeletonTable + SkeletonCalendar |
| `Toast.tsx` | ToastProvider + useToast hook, auto-dismiss 4s, 4 tipos, animación in/out |
| `Input.tsx` | Input con label, error state, focus ring, consistente con design system |
| `Select.tsx` | Select con custom chevron, label, styling consistente |
| `Modal.tsx` | Modal lightweight con escape key, backdrop blur, title + footer slots |
| `EmptyState.tsx` | Empty state con icon, title, description, action button opcional |

### Icons
| Archivo | Descripción |
|---------|-------------|
| `components/icons.tsx` | 21 SVG icon components inline (sin librería externa) |

### Bet Slip System
| Archivo | Descripción |
|---------|-------------|
| `lib/bet-slip-store.tsx` | React Context + localStorage persistence, max 20 items, confirmed history |
| `components/BetSlip.tsx` | Panel slide-in con items, stake editable, modal confirmación |
| `app/bet-slip/page.tsx` | Página completa: activas, historial, stats (staked, edge, ROI) |

### Documentación
| Archivo | Descripción |
|---------|-------------|
| `md/codex/UI_REDESIGN_CHANGELOG.md` | Este archivo |

---

## Archivos Modificados (14)

### Configuración
| Archivo | Cambios |
|---------|---------|
| `tailwind.config.ts` | Paleta ampliada (surface, panel, card, accent, secondary, warning, danger + hover/muted), boxShadow (glow, card-hover, float), 6 animations con keyframes |
| `app/globals.css` | CSS variables, focus-visible ring global, scrollbar styling, table-row-hover/zebra, expand-enter animation, gradient refinado |
| `app/providers.tsx` | Añadido ToastProvider + BetSlipProvider |
| `.claude/launch.json` | Añadido autoPort: true para dev server |

### Layout
| Archivo | Cambios |
|---------|---------|
| `components/AppShell.tsx` | Reescritura completa: nav con iconos, grupos Operativo/Admin, mobile hamburger + overlay, breadcrumbs, refresh modal, bet slip toggle |
| `components/ErrorBoundary.tsx` | Diseño mejorado con icono warning, animate-fadeIn, glow shadow |

### Páginas Core
| Archivo | Cambios |
|---------|---------|
| `app/calendar/page.tsx` | Pill selector, icon navigation, SkeletonCalendar, EmptyState, MatchCell mejorado |
| `app/match-analysis/page.tsx` | Badge confidence, SkeletonCard, EmptyState, Select, botón "Añadir al Slip", expand-enter |
| `app/odds-manual/page.tsx` | Toast feedback, Select/Button/Card/SkeletonTable, inputs con focus ring |

### Páginas Admin
| Archivo | Cambios |
|---------|---------|
| `app/pipeline-verification/page.tsx` | Card/Badge/SkeletonCard, STATUS_TO_BADGE mapping, expand-enter animation |
| `app/odds-mapping-debug/page.tsx` | Card/SkeletonCard/EmptyState, table-row-hover, MetricCard con Card |
| `app/ingest-observability/page.tsx` | Card/Button/Badge/SkeletonTable, ReadinessDot→Badge, table-row-hover |
| `app/evaluation-reports/page.tsx` | Card/Select/Input/SkeletonTable, table-row-hover, todos los sub-components actualizados |

---

## Archivos NO Tocados

- `apps/api/*` — Backend sin cambios
- `lib/api.ts` — API calls sin cambios
- `lib/constants.ts` — Constantes sin cambios
- `packages/shared/types.ts` — Tipos compartidos sin cambios

---

## Dependencias

**No se añadió ninguna dependencia nueva.** Todo implementado con:
- Tailwind CSS 3.4 (clases utility)
- React 18.3 (Context API, hooks)
- CSS keyframes (animaciones)
- SVG inline (iconos)
- localStorage (persistencia bet slip)

---

## Verificación

- `npm run build` — 0 errores TS, compilación exitosa
- Bundle sizes: 87-105 kB first load por página
- Responsive verificado: desktop (1280px), mobile (375px)
- Todas las queries de datos siguen funcionando
- Navegación con iconos y agrupación funcional
- Skeleton loaders visibles durante carga
- Toast notifications en acciones
- Bet slip: add → update stake → confirm flow funcional

---
---

# Fase 2 — Premium Visual Upgrade

**Fecha**: 2026-03-10
**Scope**: Frontend only (`apps/web`). Backend sin cambios.

---

## Resumen Ejecutivo

Mejora visual completa sobre el redesign base. Se implementó un design system premium con glassmorphism, gradientes de texto, micro-animaciones, y una estética de alto nivel con blur effects y glow shadows. Todos los componentes y páginas de usuario actualizados.

---

## Design System Tokens Añadidos

### `tailwind.config.ts`
| Token | Tipo | Descripción |
|-------|------|-------------|
| `gold` | Color | Paleta 50-950 para premium signals |
| `info` | Color | Paleta 50-950 para información general |
| `glow-accent` | Shadow | Glow verde accent (8px) |
| `glow-gold` | Shadow | Glow dorado (8px) |
| `inner-glow` | Shadow | Glow interior white/3% |
| `glass` | Shadow | Deep glass shadow (32px + inner highlight) |
| `glow-sm` | Shadow | Glow verde sutil (8px 15% opacity) |
| `pulse-glow` | Animation | Glow pulsante verde |
| `number-up` | Animation | Bounce in para contadores |
| `scale-in` | Animation | Scale 0→1 con ease-out-back |
| `progress-fill` | Animation | Relleno de barra 0→100% |
| `shimmer` | Animation | Shimmer gradient sweep |

### `globals.css`
| Utilidad | Descripción |
|----------|-------------|
| `.glass-card` | Background blur 20px + border + inner highlight shadow |
| `.glass-card-hover` | Glass card con hover: lift -1px + stronger shadow |
| `.text-gradient-accent` | Gradiente verde (22c55e → 4ade80) |
| `.text-gradient-gold` | Gradiente dorado (f5c542 → fbbf24) |
| `.text-gradient-sky` | Gradiente azul (38bdf8 → 818cf8) |
| `.stat-value` | Text-shadow sutil para números |
| `.section-divider` | Gradiente horizontal sutil |
| `.stagger-children` | Animación escalonada 50ms per child (8 items) |
| `.animate-float` | Animación flotante 3s (para empty states) |
| `.shadow-glow-sm` | Box-shadow glow verde 15% |

---

## Archivos Creados (3 componentes nuevos)

| Archivo | Descripción |
|---------|-------------|
| `components/ui/ProgressBar.tsx` | Barra de progreso con gradient fill, 5 variantes (accent/warning/danger/info/gold), 2 tamaños, label+value opcionales |
| `components/ui/Sparkline.tsx` | Mini gráfico SVG con gradient area fill, color adaptivo (verde subida, rojo bajada), dot indicador |
| `components/ui/CountUp.tsx` | Contador animado con ease-out cúbico, prefix/suffix, decimales configurables |

---

## Archivos Modificados

### Componentes UI Mejorados (8)

| Archivo | Cambios |
|---------|---------|
| `components/ui/Card.tsx` | +`glass` variant (glassmorphism CSS), +`highlight` variant (glow pulse animation), +`none` padding, hover con translateY -1px |
| `components/ui/Badge.tsx` | +`gold` variant, +`pulse` prop (animated dot con ping animation) |
| `components/ui/Modal.tsx` | Backdrop `bg-black/70 backdrop-blur-md`, panel `bg-surface/95 backdrop-blur-xl`, improved close button, refined borders `white/[0.06]` |
| `components/ui/Skeleton.tsx` | Shimmer overlay (animate-shimmer gradient sweep), containers `bg-white/[0.01]` en vez de `bg-panel/80` |
| `components/ui/Toast.tsx` | `rounded-xl`, `backdrop-blur-xl`, `shadow-2xl`, border opacity refinada, gap aumentado |
| `components/ui/EmptyState.tsx` | Float animation en icono (`animate-float` 3s), spacing mejorado, border refinado |
| `components/BetSlip.tsx` | Glass surface `bg-surface/95 backdrop-blur-xl`, glassmorphism items `bg-white/[0.02]`, glass inputs, float animation en empty state, improved hover effects |
| `components/calendar/DayModal.tsx` | Glassmorphism match buttons `bg-white/[0.02]`, hover con `shadow-glow-sm` |
| `components/calendar/MatchDetailModal.tsx` | Glass panels para empty states, best bet card `rounded-xl`, H2H items con glass bg y hover |

### Páginas Redesignadas (6)

| Archivo | Cambios |
|---------|---------|
| `app/dashboard/page.tsx` | Hero greeting con hora del día, glass stat cards con CountUp, 2-column layout desktop, ProgressBar para composite scores, ranking numbers en top opportunities, sección Real P&L |
| `components/AppShell.tsx` | Gradient sidebar, ⚽ logo, live clock, animated active indicator (green bar), backdrop-blur header, scale-in para bet slip badge, refresh modal con diagnostics |
| `app/match-analysis/page.tsx` | Glass MatchCards, ProgressBar scores, pill filters `rounded-full`, gradient header, enhanced stats bar, Sin odds badges |
| `app/bet-slip/page.tsx` | Glass stat cards, rounded-full tabs con glow, status-colored borders en settled groups, gradient header |
| `app/calendar/page.tsx` | Gradient header "Calendario", glass grid container `bg-white/[0.01]`, rounded-full competition+day pills, glassmorphism MatchCell, improved tooltips con backdrop-blur |
| `app/odds-manual/page.tsx` | Gradient header "Cuotas Manuales", glass Card wrapper, inputs con `bg-white/[0.03]` y refined focus states |
| `app/evaluation-reports/page.tsx` | Gradient header "Histórico", glass card 2-panel layout, rounded-full signal toggle, glassmorphism Metric boxes `bg-white/[0.02]` |

---

## Archivos NO Tocados

- `apps/api/*` — Backend sin cambios
- `lib/api.ts` — API calls sin cambios
- `packages/shared/types.ts` — Tipos compartidos sin cambios
- `app/pipeline-verification/page.tsx` — Admin, sin cambios premium
- `app/ingest-observability/page.tsx` — Admin, sin cambios premium
- `app/odds-mapping-debug/page.tsx` — Admin, sin cambios premium

---

## Dependencias

**No se añadió ninguna dependencia nueva.** Todo implementado con CSS/Tailwind.

---

## Verificación

- `npx tsc --noEmit` — 0 errores TypeScript
- `npm run dev` — Todas las rutas compilan sin warnings
- Verificación visual en browser: Dashboard, Match Analysis, Bet Slip, Calendar, Odds Manual, Evaluation Reports
- Todas las páginas admin siguen funcionando sin cambios

