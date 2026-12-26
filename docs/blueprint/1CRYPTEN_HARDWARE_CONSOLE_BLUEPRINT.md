# 1CRYPTEN HARDWARE CONSOLE — Blueprint Conceitual & Arquitetura (V230+)

> Documento de visão, fluxo de telas, arquitetura de IA embarcada e roadmap do **Terminal Quantitativo Dedicado 1Crypten** (Console Inclinado ~40° + App Mobile Wise).

## 1. Conceito Disruptivo: Por que Hardware Dedicado?
- **Soberania de Chaves**: As API Keys da OKX (sem permissão de saque) ficam criptografadas dentro do aparelho do usuário, nunca na nuvem de terceiros.
- **Zero Custo de Nuvem por Cliente**: O motor Python (`FastAPI` + `WebSocket OKX` + `507 pares`) roda 24/7 no hardware local consumindo ~5–15W.
- **Instrumento Físico, não Tablet**: Boot direto em modo Kiosk proprietário, controles táteis físicos (Dial em alumínio, chave `PAPER / REAL`, botão `FLATTEN` e LED de estado) e voz integrada.

## 2. Comparativo Estratégico (Umbrel Home vs Start9 vs 1Crypten)
- **Umbrel Home** (~$399–$549, Intel N97/N100/N150, `umbrelOS`): foco em nuvem doméstica e loja de apps; sem tela dedicada e sem motor de trading nativo.
- **Start9 Server One** (~$650–$899+, AMD Ryzen, `StartOS`): foco em privacidade FOSS e rede Tor/WireGuard; sem tela dedicada e sem motor quantitativo.
- **1Crypten Console**: Terminal financeiro ativo de mesa com tela dedicada, controles físicos táteis e **também** empacotável como app Docker para quem já possui Umbrel/Start9.

## 3. Fluxo Completo das Telas do Hardware (Console 40°)
1. **Tela 0 — Boot & Onboarding QR**: Inicialização direta sem sistema operacional visível; exibe QR Code para pareamento imediato com o `/mobile` do celular e inserção segura da API Key OKX.
2. **Tela 1 — Ambient Desk (Home Padrão)**: Desenhada para leitura a 1–2m de distância. Exibe Equity Total (`$100,000.00`), Piso Soberano, pílula do Farol BTC (`4H + 2H BULL + 1D >= SMA8`), slots ativos (`0/8`) e barra de LED inferior.
3. **Tela 2 — Gráfico & Dial Switcher**: Girar o dial físico alterna entre `BTC`, `ETH`, `SOL` e os slots abertos; clicar abre detalhes de Entrada, Risco Zero (`+45%`) e Stop (`-35% Cap`).
4. **Tela 3 — Custódia & Escadinha (`2+2+2+2`)**: Lista tátil de posições abertas com ROI líquido e botões rápidos (inclui botão físico `FLATTEN` protegido para zerar emergência).
5. **Tela 4 — Hermes Voice (Copiloto Dedicado do Hardware)**: Pressionar o dial ativa *Push-to-Talk* com microfone/alto-falante embutidos. O Hermes responde por voz usando contexto vivo + RAG (`963` chunks) + OpenViking (`viking://`) + telemetria física do aparelho.
6. **Tela 5 — Saúde do Hardware & OTA**: Ping OKX (`~14 ms`), temperatura/CPU/RAM, status da chave `PAPER / REAL` e atualização automática OTA (`V230` → `V231`).

## 4. Pilha de IA Embarcada (Já existente no ecossistema)
- **Hermes + Laya Neural System 1**: Cognição reflexa e conversação.
- **OpenViking (`viking://` L0/L1/L2) + RAG (`RAGService`)**: Memória episódica de trades e conhecimento completo das regras.
- **Kronos-mini (4.1M params)**: Previsão temporal em CPU (~200 MB RAM).
- **Qwen3 GGUF Offline + `edge-tts`**: Opção 100% privada sem nuvem, ou Cloud Boost opcional (DeepSeek/Gemini).
- **MCP 2.x (`/mcp`) + DatasetGenerator JSONL**: Integração local e aprendizado contínuo.

## 5. Especificação de Hardware & Roadmap
- **Tier 1 (Cloud-Hybrid)**: Mini PC Intel N100 (8–16 GB RAM, NVMe) + Display Touch + Dial/Switch USB-HID.
- **Tier 2 (100% Offline + Voz Local)**: Mini PC AMD Ryzen ou Jetson Orin Nano (16–32 GB RAM).
- **Roadmap em 3 Fases**:
  1. Validar ciclo **V230** em `REAL` (60–90 dias, lote piloto).
  2. MVP **10–20 unidades** com imagem Docker/Linux Kiosk + App `/mobile` pareado via túnel criptografado.
  3. Produção com chassi em alumínio usinado 40°, dial físico, chave `PAPER/REAL`, LED de status e OTA.
