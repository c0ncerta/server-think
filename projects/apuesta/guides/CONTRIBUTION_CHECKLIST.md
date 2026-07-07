# Contribution Checklist

Use this checklist before merging changes into `apuesta`.

## Before coding

- confirm whether the change touches `apps/api`, `apps/web`, `packages/shared`, or infrastructure
- identify whether the change affects a public route, admin route, shared type, or only internal behavior
- if touching admin/observability/evaluation flows, assume contract sensitivity by default

## During implementation

- keep routers thin and move domain logic into services
- prefer extending existing shared UI primitives over adding page-local one-off controls
- avoid tracking generated artifacts or local environments
- if a query becomes more specific or more frequent, check whether an existing index still matches it

## Before merging

- run `make check-repo-hygiene`
- run `make test-api`
- run `make test-web` when web or shared types changed
- run `make build-web` when web or shared types changed
- run `make generate-types` when backend schemas/routes changed

## Contract checklist

- if a FastAPI route returns operational errors, document the relevant `responses={...}` in OpenAPI
- preserve the normalized error shape:

```json
{
  "detail": "Human-readable message",
  "error": {
    "code": "SOME_CODE",
    "message": "Human-readable message",
    "details": []
  }
}
```

- if backend payloads changed, update `packages/shared`
- if frontend consumes the route directly, confirm the UI still handles loading, empty, and error states

## Backend architecture checklist

- router: only HTTP concerns
- service: business logic and response assembly
- model: schema/index definition
- migration: physical DB change

If a change violates that split, document why.

## Frontend checklist

- use semantic variants (`primary`, `secondary`, `ghost`, `danger`) instead of ad hoc class piles
- prefer shared admin framing components for private pages
- keep accessibility basics intact: labels, focus states, button semantics, loading/error feedback
- if a page has an operator-facing hero/summary layer, keep the top-of-page priority signal explicit
- if alert ranking or dashboard prioritization changes, update the matching route/component web tests
- for route-level UI changes, cover at least one populated state and one empty or fallback state when practical

## Docs checklist

- update [ENGINEERING_BASELINE.md](/Users/mzzo/git/apuesta/guides/ENGINEERING_BASELINE.md) if the canonical workflow changed
- update README if onboarding or runtime setup changed
- update runbooks when operational behavior changed
