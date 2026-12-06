# GilaniAI — Shared UI Package

> **Phase 1 status:** Minimal structure established. No shared components implemented yet.

This package will contain shared UI component primitives used by both `apps/site` and `apps/web`.

## Philosophy

Only components that are **genuinely shared** between multiple applications belong here.
Do not add application-specific components, business logic, or service calls.

## When to add a component

- It is used by two or more workspace applications.
- It has no dependency on application-specific routing, auth, or state management.
- It has clear, documented props.

## Development

```sh
pnpm --filter @gilaniai/ui typecheck
```
