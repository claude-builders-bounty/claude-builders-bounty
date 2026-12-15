def generate_claude_md():
    return """# CLAUDE.md - SaaS Project Guidelines

## Stack & Versions
- Framework: Next.js 15 (App Router)
- Database: SQLite (via better-sqlite3)
- Styling: Tailwind CSS
- Language: TypeScript (strict mode)

## Folder Structure
- /app: App Router pages and API routes
- /components: Reusable UI components
- /lib: Core utilities and database connection
- /db: Migrations and schema definitions

## SQL / Migration Conventions
- Use explicit timestamped migration files.
- Always wrap transactions in try/catch blocks with rollbacks.

## Component Patterns
- Server Components by default; use 'use client' only for interactive state.

## What We Don't Do
- Never use ORMs with heavy abstraction; write explicit SQL for predictable performance.
"""
