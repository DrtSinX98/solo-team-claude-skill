# TAD — technical architecture, {{PROJECT_NAME}}

Status: draft v0.1, {{DATE}}. Requirements: `docs/PRD.md`. Rules: `CLAUDE.md`.

## 1. Tree

```
{{PROJECT_ROOT}}/
  {{FOLDER}}/     {{what it holds}}
```

## 2. Layers

<!-- note: the parts of the system and the one rule between them (who may call whom, what must stay pure or dependency-free). A small ASCII diagram is welcome. -->
{{LAYERS}}

<!-- if research -->
## 3. Data and model flow

raw data ({{WHERE}}) → {{PREPROCESSING}} → {{MODEL / ANALYSIS}} → results ({{WHERE}}) → figures and tables ({{WHERE}}).

| Step | Code | Input | Output |
|---|---|---|---|
| {{STEP}} | {{PATH}} | {{INPUT}} | {{OUTPUT}} |

## 4. Runtime and compute

Local: {{ENVIRONMENT, HOW TO CREATE IT}}. Remote: {{HPC / CLOUD, OR "none"}}. Typical run: {{TIME, MEMORY, GPU}}.

## 5. Reproducibility

Every result folder records the command, the config, the code commit and the data version. Seeds: {{HOW}}. Environment pinned in {{FILE}}.
<!-- end -->
<!-- if engineering -->
## 3. Interfaces

| Interface | Between | Shape |
|---|---|---|
| {{API / CLI / FILE FORMAT}} | {{A → B}} | {{SIGNATURE OR SCHEMA}} |

## 4. Processes and state

{{WHAT RUNS WHERE, WHAT RUNS IN THE BACKGROUND, WHERE STATE AND SETTINGS LIVE}}.

## 5. Packaging and deployment

{{HOW IT IS BUILT, SHIPPED AND INSTALLED}}.
<!-- end -->

## 6. Testing

`{{TEST_COMMAND}}` runs {{WHAT}}; `{{LINT_COMMAND}}` runs {{WHAT}}. {{FIXTURES, FAKES, WHAT IS NOT AUTOMATED}}.

## 7. Decisions (ADR one-liners)

<!-- note: one line each, newest first: date, decision, reason. Seed with the stack choices made during setup. -->
- {{DATE}} {{DECISION}} — {{REASON}}.
