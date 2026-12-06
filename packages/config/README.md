# GilaniAI — Shared Configuration Package

> **Phase 1 status:** Minimal structure established.

This package contains shared TypeScript, ESLint, and build configurations for GilaniAI workspace packages and applications.

## Exports

| Export                      | Purpose                                                |
| --------------------------- | ------------------------------------------------------ |
| `@gilaniai/config/tsconfig` | Shared TypeScript base configuration                   |
| `@gilaniai/config/eslint`   | Shared ESLint configuration base (Phase 1 placeholder) |

## Usage

In an app's `tsconfig.json`:

```json
{
  "extends": "@gilaniai/config/tsconfig"
}
```
