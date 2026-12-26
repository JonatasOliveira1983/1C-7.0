# 1Crypten — Grok / xAI Engineered Minimalist Design System (V235)

> Fonte única de verdade visual para todas as superfícies do 1Crypten (`cockpit.html`, `telemetry.html`, `mobile_app.html`, `hermes.html`, `plutus.html`, `shell.js`).
> Inspirado no **xAI / Grok Design System** (`getdesign.md/xai`): minimalismo brutalista de engenharia sobre preto absoluto (`#0a0a0a`), superfícies grafite (`#141414` / `#191919`), bordas *hairline* translúcidas (`1px`), pílulas monocromáticas brancas (`#ffffff` com tinta `#0a0a0a`), zero emojis, acento sutil **Grok Sunset (`#ff7a17`)** e cores semânticas reservadas exclusivamente aos sinais de trading (LONG/SHORT/Motor #1/Motor #2).

---

## 1. Filosofia Visual
- **Interface Neutra, Sinais Vivos**: toda a cromagem (navegação, cards, botões, abas) é monocromática em preto, grafite e branco puro. Isso garante que **Verde (`LONG`/Lucro)**, **Vermelho (`SHORT`/Stop)** e **Azul (`M2 • RAYNER 4H`)** saltem aos olhos sem ruído visual.
- **Zero Glow Excessivo**: sem sombras neon pesadas, sem gradientes decorativos, sem emojis — precisão de console aeroespacial.
- **Suporte Nativo Dark & Light**: alternância instantânea via `data-theme="dark" | "light"` persistida em `localStorage("1c_theme")`.

---

## 2. Tokens de Cor

### Modo Escuro (`[data-theme="dark"]`, padrão principal)
| Token | Valor | Uso |
|---|---|---|
| `--bg-base` | `#0a0a0a` | Canvas absoluto (xAI Deep Black) |
| `--bg-surface` | `#111111` | Barras e superfícies estruturais |
| `--bg-card` | `#141414` | Cards e painéis principais |
| `--bg-card-subtle` | `#191919` | Sub-superfícies, inputs e chips |
| `--bg-elevated` | `#222222` | Hover / estado elevado |
| `--border-subtle` | `rgba(255, 255, 255, 0.10)` | Hairline `1px` padrão |
| `--border-strong` | `rgba(255, 255, 255, 0.24)` | Contorno de botões secundários |
| `--text-bright` | `#ffffff` | Títulos, preços e saldos principais |
| `--text-normal` | `#dadbdf` | Texto corpo |
| `--text-dim` | `#7d8187` | Metadados e rótulos técnicos |
| `--xai-accent` | `#ffffff` | CTA primário e aba ativa (texto `#0a0a0a`) |
| `--xai-orange` | `#ff7a17` | Acento Grok Sunset (tags de destaque / Motor #1) |
| `--green` | `#10b981` | Alta / LONG / lucro |
| `--red` | `#ef4444` | Baixa / SHORT / stop |
| `--blue` | `#60a5fa` | Motor #2 (`M2 • RAYNER 4H`) / Risco Zero |

### Modo Claro (`[data-theme="light"]`)
| Token | Valor | Uso |
|---|---|---|
| `--bg-base` | `#fafafa` | Canvas claro minimalista |
| `--bg-surface` | `#ffffff` | Barras e superfícies |
| `--bg-card` | `#ffffff` | Cards |
| `--bg-card-subtle` | `#f3f4f6` | Sub-superfícies e chips |
| `--border-subtle` | `rgba(10, 10, 10, 0.10)` | Hairline `1px` |
| `--text-bright` | `#0a0a0a` | Títulos e valores principais |
| `--text-normal` | `#27272a` | Texto corpo |
| `--text-dim` | `#71717a` | Metadados |
| `--xai-accent` | `#0a0a0a` | CTA primário e aba ativa (texto `#ffffff`) |
| `--xai-orange` | `#ea580c` | Acento Grok Sunset |
| `--green` | `#059669` | Alta / LONG / lucro |
| `--red` | `#dc2626` | Baixa / SHORT / stop |
| `--blue` | `#2563eb` | Motor #2 (`M2 • RAYNER 4H`) |

---

## 3. Tipografia & Formas
- **Display / UI**: `'Inter', -apple-system, BlinkMacSystemFont, sans-serif` (tracking negativo `-0.02em` em valores hero).
- **Dados / Telemetria / Eyebrows**: `'JetBrains Mono', ui-monospace, monospace` com `font-variant-numeric: tabular-nums` e `letter-spacing: 0.06em` em rótulos `UPPERCASE`.
- **Raios de Borda**:
  - Botões, pílulas de motor e abas: `9999px`
  - Cards principais: `16px` | Sub-cards / chips: `10px`
