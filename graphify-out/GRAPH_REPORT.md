# Graph Report - AppTemplate  (2026-11-28)

## Corpus Check
- Corpus is ~6,094 words - fits in a single context window. You may not need a graph.

## Summary
- 194 nodes · 247 edges · 41 communities (11 shown, 30 thin omitted)
- Extraction: 100% EXTRACTED · 0% INFERRED · 0% AMBIGUOUS
- Semantic extraction token usage was unavailable from the agent runtime.
- Integrity check found five dependency edges from the coffee package with unresolved endpoints (Alembic, asyncpg, FastAPI, pydantic-settings and SQLAlchemy). These edges are absent from the export.

## Community Hubs (Navigation)
- Frontend development dependencies
- GPS and stop monitoring
- Trip verdicts and incidents
- Application TypeScript settings
- Node TypeScript settings
- Simulation runs and reference data
- React application entry
- Frontend icon sprite
- Frontend package scripts
- GitHub issue publishing
- Lightning bolt favicon
- TypeScript project references
- Compose services
- Frontend environment types
- Python package metadata

## God Nodes (most connected - your core abstractions)
1. `compilerOptions` - 18 edges
2. `Бизнес-фичи проекта` - 17 edges
3. `Видение проекта` - 16 edges
4. `compilerOptions` - 15 edges
5. `GPS-трек` - 10 edges
6. `Прогон` - 9 edges
7. `Отчёт рейса` - 9 edges
8. `F01 · Проверка плана рейса` - 9 edges
9. `Рейс` - 8 edges
10. `Посещение остановки` - 6 edges

## Surprising Connections (you probably didn't know these)
- `Видение проекта` --cites--> `Симулятор телематики и интеллектуальный контроль выполнения маршрутов`  [EXTRACTED]
  docs/vision.md → docs/task.md
- `F01 · Проверка плана рейса` --references--> `Направление маршрута`  [EXTRACTED]
  docs/features.md → docs/CONTEXT.md
- `F01 · Проверка плана рейса` --references--> `Рейс`  [EXTRACTED]
  docs/features.md → docs/CONTEXT.md
- `Отчёт рейса` --references--> `Посещение остановки`  [EXTRACTED]
  docs/summary.md → docs/CONTEXT.md
- `F02 · Симуляция движения по расписанию` --references--> `Прогон`  [EXTRACTED]
  docs/features.md → docs/CONTEXT.md

## Import Cycles
- None detected.

## Communities (41 total, 30 thin omitted)

### Community 0 - "Frontend development dependencies"
Cohesion: 0.10
Nodes (29): devDependencies, eslint@^10.15.0, @eslint/js@^10.0.1, eslint-plugin-react-hooks@^7.1.1, eslint-plugin-react-refresh@^0.5.8, globals@^17.14.0, @types/node@^26.6.6, @types/react@^19.3.0 (+21 more)

### Community 1 - "GPS and stop monitoring"
Cohesion: 0.13
Nodes (24): Обнаруженное событие, GPS-трек, Плановое время посещения остановки, Посещение остановки, Неподтверждённое прохождение, Расчётные времена промежуточных остановок, F01 · Проверка плана рейса, F02 · Симуляция движения по расписанию (+16 more)

### Community 2 - "Trip verdicts and incidents"
Cohesion: 0.17
Nodes (20): Сход с маршрута, Рейс, Вердикт рейса, F05 · Наблюдение за автобусами на карте, F08 · Зачёт рейса с объяснением решения, F10 · Разбор инцидента в записи, F14 · Анализ результатов перевозок, Аналитика (+12 more)

### Community 3 - "Application TypeScript settings"
Cohesion: 0.10
Nodes (19): compilerOptions, allowArbitraryExtensions, allowImportingTsExtensions, erasableSyntaxOnly, jsx, lib, module, moduleDetection (+11 more)

### Community 4 - "Node TypeScript settings"
Cohesion: 0.12
Nodes (16): compilerOptions, allowImportingTsExtensions, erasableSyntaxOnly, lib, module, moduleDetection, noEmit, noFallthroughCasesInSwitch (+8 more)

### Community 5 - "Simulation runs and reference data"
Cohesion: 0.20
Nodes (14): Направление маршрута, Эталонная разметка, Эталонный вердикт, Маршрут, Прогон, Сценарий, F03 · Моделирование нарушений движения, F09 · Оперативная сводка по прогону (+6 more)

### Community 6 - "React application entry"
Cohesion: 0.19
Nodes (7): Frontend HTML entry point, dependencies, react@^19.3.1, react-dom@^19.3.1, App(), react, react-dom

### Community 7 - "Frontend icon sprite"
Cohesion: 0.29
Nodes (7): Bluesky butterfly icon, Discord logo icon, Documentation icon with code brackets, GitHub Octocat icon, Social profile and star icon, Frontend SVG icon sprite, X logo icon

### Community 8 - "Frontend package scripts"
Cohesion: 0.40
Nodes (5): scripts, build, dev, lint, preview

### Community 9 - "GitHub issue publishing"
Cohesion: 0.67
Nodes (3): Формат GitHub issue, GitHub Projects, to-issue

### Community 10 - "Lightning bolt favicon"
Cohesion: 0.67
Nodes (3): Lightning bolt alpha mask, Gaussian blur on colored highlights, Purple lightning bolt favicon

## Knowledge Gaps
- **20 isolated node(s):** `coffee`, `GitHub Projects`, `Формат GitHub issue`, `Разбор требований командой`, `Соблюдение расписания` (+15 more)
  These have ≤1 connection - possible missing edges or undocumented components. (Counts symbols only; 97 node(s) total have ≤1 connection when file, concept and rationale nodes are included.)
- **30 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `Бизнес-фичи проекта` connect `GPS and stop monitoring` to `Trip verdicts and incidents`, `Simulation runs and reference data`?**
  _High betweenness centrality (0.035) - this node is a cross-community bridge._
- **What connects `coffee`, `GitHub Projects`, `Формат GitHub issue` to the rest of the system?**
  _20 weakly-connected nodes found - possible documentation gaps or missing edges._
- **Should `Frontend development dependencies` be split into smaller, more focused modules?**
  _Cohesion score 0.09879032258064516 - nodes in this community are weakly interconnected._
- **Why does `Видение проекта` connect `Trip verdicts and incidents` to `GPS and stop monitoring`, `Simulation runs and reference data`?**
  _High betweenness centrality (0.022) - this node is a cross-community bridge._
- **Should `GPS and stop monitoring` be split into smaller, more focused modules?**
  _Cohesion score 0.13 - nodes in this community are weakly interconnected._
- **Should `Application TypeScript settings` be split into smaller, more focused modules?**
  _Cohesion score 0.1 - nodes in this community are weakly interconnected._
- **Should `Node TypeScript settings` be split into smaller, more focused modules?**
  _Cohesion score 0.11764705882352941 - nodes in this community are weakly interconnected._