/* ==========================================================================
   1CRYPTEN V241 — OBSIDIAN SPACE UNIFIED SHELL & SIDEBAR (1crypten.space)
   Obsidian Dark Space (#05070B), Fluid Glass Header, Sliding Nav Indicator,
   Vector 1C Brand Identity & Official Wordmark. Zero Emojis.
   ========================================================================== */

(function () {
  // Lock 100% Obsidian Dark Space theme across the entire platform
  document.documentElement.setAttribute("data-theme", "dark");
  localStorage.setItem("1c_theme", "dark");

  // Inject official 1C SVG Favicon + Space Grotesk / Inter / JetBrains Mono fonts
  (function injectBrandHead() {
    document.querySelectorAll('link[rel="icon"], link[rel="shortcut icon"]').forEach(function (el) { el.remove(); });
    const fav = document.createElement("link");
    fav.rel = "icon";
    fav.type = "image/svg+xml";
    fav.href = "/static/assets/brand/1crypten_icon.svg";
    document.head.appendChild(fav);

    if (!document.getElementById("1c-brand-fonts")) {
      const fonts = document.createElement("link");
      fonts.id = "1c-brand-fonts";
      fonts.rel = "stylesheet";
      fonts.href = "https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&family=JetBrains+Mono:wght@500;600;700&family=Space+Grotesk:wght@500;600;700&display=swap";
      document.head.appendChild(fonts);
    }
  })();

  const ICONS = {
    menu: `<svg aria-hidden="true" class="sh-ico" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><line x1="3" y1="12" x2="21" y2="12"/><line x1="3" y1="6" x2="21" y2="6"/><line x1="3" y1="18" x2="21" y2="18"/></svg>`,
    close: `<svg aria-hidden="true" class="sh-ico" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><line x1="18" y1="6" x2="6" y2="18"/><line x1="6" y1="6" x2="18" y2="18"/></svg>`,
    cockpit: `<svg aria-hidden="true" class="sh-ico" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><rect x="3" y="3" width="7" height="7" rx="1.5"/><rect x="14" y="3" width="7" height="7" rx="1.5"/><rect x="14" y="14" width="7" height="7" rx="1.5"/><rect x="3" y="14" width="7" height="7" rx="1.5"/></svg>`,
    home: `<svg aria-hidden="true" class="sh-ico" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M3 10.5L12 3l9 7.5"/><path d="M5 9.5V20a1 1 0 0 0 1 1h12a1 1 0 0 0 1-1V9.5"/></svg>`,
    hermes: `<svg aria-hidden="true" class="sh-ico" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><polygon points="12 2 15.09 8.26 22 9.27 17 14.14 18.18 21.02 12 17.77 5.82 21.02 7 14.14 2 9.27 8.91 8.26 12 2"/></svg>`,
    docs: `<svg aria-hidden="true" class="sh-ico" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/><polyline points="14 2 14 8 20 8"/><line x1="16" y1="13" x2="8" y2="13"/><line x1="16" y1="17" x2="8" y2="17"/></svg>`,
    chat: `<svg aria-hidden="true" class="sh-ico" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z"/></svg>`,
    pulse: `<svg aria-hidden="true" class="sh-ico" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><polyline points="22 12 18 12 15 21 9 3 6 12 2 12"/></svg>`,
    signals: `<svg aria-hidden="true" class="sh-ico" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M4.9 19.1C1 15.2 1 8.8 4.9 4.9"/><path d="M7.8 16.2c-2.3-2.3-2.3-6.1 0-8.5"/><circle cx="12" cy="12" r="2"/><path d="M16.2 7.8c2.3 2.3 2.3 6.1 0 8.5"/><path d="M19.1 4.9C23 8.8 23 15.1 19.1 19"/></svg>`,
    plutus: `<svg aria-hidden="true" class="sh-ico" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><circle cx="12" cy="12" r="9"/><path d="M12 7v10M15.5 10.5H10a2 2 0 0 0 0 4h4a2 2 0 0 1 0 4H8.5"/></svg>`,
    sun: `<svg aria-hidden="true" class="sh-ico" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><circle cx="12" cy="12" r="4"/><path d="M12 2v2M12 20v2M4.93 4.93l1.41 1.41M17.66 17.66l1.41 1.41M2 12h2M20 12h2M6.34 17.66l-1.41 1.41M19.07 4.93l-1.41 1.41"/></svg>`,
    moon: `<svg aria-hidden="true" class="sh-ico" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><path d="M21 12.79A9 9 0 1 1 11.21 3 7 7 0 0 0 21 12.79z"/></svg>`,
    mobile: `<svg aria-hidden="true" class="sh-ico" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><rect x="6" y="2" width="12" height="20" rx="2"/><line x1="12" y1="18" x2="12.01" y2="18"/></svg>`
  };

  window.SHELL_ICONS = ICONS;

  function updateThemeButtons(theme) {
    const isLight = theme === "light";
    const iconHtml = isLight ? ICONS.moon : ICONS.sun;
    const labelText = isLight ? "Escuro" : "Claro";
    const btn = document.getElementById("shell-theme-toggle");
    if (btn) {
      btn.innerHTML = `${iconHtml}<span class="desktop-only" style="font-size:11px;font-weight:600;">${labelText}</span>`;
      btn.title = isLight ? "Mudar para Modo Escuro" : "Mudar para Modo Claro";
    }
    const sideBtn = document.getElementById("sidebar-theme-toggle");
    if (sideBtn) {
      sideBtn.innerHTML = `${iconHtml}<span>Modo ${labelText}</span>`;
    }
  }

  window.toggle1CTheme = function () {
    const current = document.documentElement.getAttribute("data-theme") || "dark";
    const next = current === "dark" ? "light" : "dark";
    document.documentElement.setAttribute("data-theme", next);
    localStorage.setItem("1c_theme", next);
    updateThemeButtons(next);
    window.dispatchEvent(new CustomEvent("1c-theme-change", { detail: { theme: next } }));
  };

  window.toggleSidebar = function () {
    const el = document.getElementById("app-sidebar");
    const ov = document.getElementById("app-sidebar-overlay");
    if (el) el.classList.toggle("sidebar-open");
    if (ov) ov.classList.toggle("active");
  };

  function setVitalDot(vitalName, state) {
    const dot = document.querySelector(`.sh-vital-dot[data-vital="${vitalName}"]`);
    if (!dot) return;
    if (state === "ok") {
      dot.style.background = "var(--green)";
    } else if (state === "warn") {
      dot.style.background = "var(--gold)";
    } else {
      dot.style.background = "var(--red)";
    }
  }

  function mountSidebar(activePage) {
    const overlayEl = document.createElement("div");
    overlayEl.id = "app-sidebar-overlay";
    overlayEl.onclick = window.toggleSidebar;
    document.body.appendChild(overlayEl);

    const sidebarEl = document.createElement("aside");
    sidebarEl.id = "app-sidebar";
    sidebarEl.innerHTML = `
      <div class="sh-sidebar-head">
        <div style="display: flex; align-items: center; gap: 10px;">
          <img src="/static/assets/brand/1crypten_logo_full.png" alt="1Crypten" style="height: 30px; width: auto; display: block;" />
        </div>
        <button onclick="window.toggleSidebar()" class="sh-close-btn" title="Fechar Menu">
          ${ICONS.close}
        </button>
      </div>

      <div style="padding: 12px 14px 8px 14px; display: flex; flex-direction: column; gap: 8px;">
        <a href="/hermes" class="wise-cta-pill">
          ${ICONS.chat}
          <span>Chat Hermes AI</span>
        </a>
      </div>

      <div class="sh-scroll">
        <div class="sh-sec-title">Navegação</div>
        <div style="display: flex; flex-direction: column; gap: 4px; padding: 0 10px;">
          <a href="/" class="sh-link ${activePage === 'home' ? 'active' : ''}">
            ${ICONS.home}<span>Home</span>
          </a>
          <a href="/cockpit" class="sh-link ${activePage === 'cockpit' ? 'active' : ''}">
            ${ICONS.cockpit}<span>Cockpit</span>
          </a>
          <a href="/signals" class="sh-link ${activePage === 'signals' ? 'active' : ''}">
            ${ICONS.signals}<span>Sala de Sinais</span>
          </a>
          <a href="/mobile" class="sh-link ${activePage === 'mobile' ? 'active' : ''}">
            ${ICONS.mobile}<span>App Mobile</span>
          </a>
          <a href="/telemetry" class="sh-link ${(activePage === 'observatory' || activePage === 'telemetry') ? 'active' : ''}">
            ${ICONS.pulse}<span>Telemetria</span>
          </a>
          <a href="/plutus" class="sh-link ${activePage === 'plutus' ? 'active' : ''}">
            ${ICONS.plutus}<span>Plutus</span>
          </a>
          <a href="/hermes" class="sh-link ${activePage === 'hermes' ? 'active' : ''}">
            ${ICONS.hermes}<span>Hermes</span>
          </a>
          <a href="/docs" target="_blank" class="sh-link">
            ${ICONS.docs}<span>API Docs</span>
          </a>
        </div>

        <div class="sh-sec-title" style="margin-top: 16px;">Motores Conectados</div>
        <div id="vitals-strip" style="padding: 6px 14px; display: flex; flex-direction: column; gap: 6px;">
          <div class="sh-vital-item">
            <span class="sh-vital-dot" data-vital="rayner" style="background:#60a5fa;"></span>
            <span class="sh-vital-label">Rayner 4H (ELITE 11)</span>
            <span class="sh-vital-state">ATIVO</span>
          </div>
          <div class="sh-vital-item">
            <span class="sh-vital-dot" data-vital="laya" style="background:#0ecb81;"></span>
            <span class="sh-vital-label">Laya News Sentinel</span>
            <span class="sh-vital-state">ATIVO</span>
          </div>
          <div class="sh-vital-item">
            <span class="sh-vital-dot" data-vital="hermes"></span>
            <span class="sh-vital-label">Hermes Orchestrator</span>
            <span class="sh-vital-state">ONLINE</span>
          </div>
          <div class="sh-vital-item">
            <span class="sh-vital-dot" data-vital="okx"></span>
            <span class="sh-vital-label">OKX WebSocket</span>
            <span class="sh-vital-state">SYNC</span>
          </div>
          <div class="sh-vital-item">
            <span class="sh-vital-dot" data-vital="db"></span>
            <span class="sh-vital-label">Persistência SSOT</span>
            <span class="sh-vital-state">OK</span>
          </div>
        </div>
      </div>

      <div class="sh-sidebar-foot">
        <div style="display: flex; justify-content: space-between; font-family: var(--font-mono); font-size: 10px;">
          <span>1CRYPTEN.SPACE</span>
          <span style="color: #00d4ff; font-weight: 700;">V241 CONGELADA</span>
        </div>
        <div style="font-family: var(--font-mono); font-size: 9px; color: var(--text-dim);">
          Adaptive Brain • OKX ELITE 11 • 24/7
        </div>
      </div>
    `;
    document.body.appendChild(sidebarEl);
  }

  function mountHeader(activePage) {
    const headerEl = document.createElement("header");
    headerEl.id = "lamborghini-header";
    headerEl.innerHTML = `
      <div class="shell-header-bar">
        <div style="display: flex; align-items: center; gap: 10px; flex-shrink: 0;">
          <button id="shell-sidebar-toggle" onclick="window.toggleSidebar()" class="shell-menu-btn" title="Menu">
            ${ICONS.menu}
          </button>
          <a href="/" style="display: flex; align-items: center; gap: 9px; text-decoration: none;">
            <img src="/static/assets/brand/1crypten_icon.svg" alt="1C" class="sh-brand-svg" />
            <span class="wise-brand-title">1CRYPTEN</span>
            <span class="sh-version-pill">V241</span>
          </a>
        </div>

        <nav class="desktop-nav" id="shell-desktop-nav" aria-label="Navegação Principal">
          <div id="nav-sliding-pill" class="nav-sliding-pill" aria-hidden="true"></div>
          <a href="/" class="nav-item ${activePage === 'home' ? 'active' : ''}">
            ${ICONS.home}<span>Home</span>
          </a>
          <a href="/cockpit" class="nav-item ${activePage === 'cockpit' ? 'active' : ''}">
            ${ICONS.cockpit}<span>Cockpit</span>
          </a>
          <a href="/signals" class="nav-item ${activePage === 'signals' ? 'active' : ''}">
            ${ICONS.signals}<span>Sinais</span>
          </a>
          <a href="/telemetry" class="nav-item ${(activePage === 'observatory' || activePage === 'telemetry') ? 'active' : ''}">
            ${ICONS.pulse}<span>Telemetria</span>
          </a>
          <a href="/plutus" class="nav-item ${activePage === 'plutus' ? 'active' : ''}">
            ${ICONS.plutus}<span>Plutus</span>
          </a>
          <a href="/hermes" class="nav-item ${activePage === 'hermes' ? 'active' : ''}">
            ${ICONS.hermes}<span>Hermes</span>
          </a>
        </nav>

        <div style="display: flex; align-items: center; gap: 8px; flex-shrink: 0;">
          <a href="/mobile" class="mobile-app-shortcut" title="Abrir App Mobile">App Mobile</a>
          <div style="display: flex; align-items: center; gap: 6px; padding-left: 4px;">
            <span class="desktop-only" style="font-size: 11px; color: var(--text-dim); font-weight: 600;">Equity</span>
            <span id="shell-networth" class="shell-networth-val">$20,000.00</span>
          </div>
          <span id="shell-mode" class="shell-mode-pill">PAPER</span>
        </div>
      </div>
    `;

    const styleEl = document.createElement("style");
    styleEl.textContent = `
      .sh-ico {
        width: 15px;
        height: 15px;
        flex-shrink: 0;
        display: inline-block;
        vertical-align: middle;
      }

      .shell-header-bar {
        height: 52px;
        background: rgba(5, 7, 11, 0.80);
        backdrop-filter: blur(18px);
        -webkit-backdrop-filter: blur(18px);
        border-bottom: 1px solid rgba(255, 255, 255, 0.08);
        display: flex;
        align-items: center;
        justify-content: space-between;
        padding: 0 18px;
        z-index: 1000;
        position: sticky;
        top: 0;
        box-sizing: border-box;
        width: 100%;
      }

      .sh-brand-svg {
        width: 22px;
        height: 22px;
        display: block;
        flex-shrink: 0;
      }

      .wise-brand-title {
        font-weight: 700;
        font-size: 15px;
        letter-spacing: -0.025em;
        color: #f8fafc;
        font-family: 'Space Grotesk', var(--font-sans, sans-serif);
      }

      .sh-version-pill {
        font-size: 10px;
        font-weight: 700;
        font-family: 'JetBrains Mono', var(--font-mono, monospace);
        padding: 2px 8px;
        border-radius: 9999px;
        background: rgba(0, 212, 255, 0.10);
        color: #00d4ff;
        border: 1px solid rgba(0, 212, 255, 0.28);
      }

      .shell-menu-btn,
      .sh-close-btn {
        background: rgba(255, 255, 255, 0.04);
        border: 1px solid rgba(255, 255, 255, 0.10);
        color: #cbd5e1;
        height: 32px;
        width: 32px;
        border-radius: 9999px;
        display: inline-flex;
        align-items: center;
        justify-content: center;
        cursor: pointer;
        transition: background-color 0.16s ease, border-color 0.16s ease, color 0.16s ease;
      }

      .shell-menu-btn:hover,
      .sh-close-btn:hover {
        background: rgba(0, 212, 255, 0.12);
        border-color: rgba(0, 212, 255, 0.35);
        color: #ffffff;
      }

      .desktop-nav {
        display: flex;
        align-items: center;
        gap: 4px;
        position: relative;
        padding: 3px;
        border-radius: 9999px;
        background: rgba(255, 255, 255, 0.03);
        border: 1px solid rgba(255, 255, 255, 0.06);
      }

      .nav-sliding-pill {
        position: absolute;
        top: 3px;
        left: 0;
        height: calc(100% - 6px);
        border-radius: 9999px;
        background: rgba(0, 212, 255, 0.14);
        border: 1px solid rgba(0, 212, 255, 0.35);
        transition: transform 0.28s cubic-bezier(0.22, 1, 0.36, 1), width 0.28s cubic-bezier(0.22, 1, 0.36, 1), opacity 0.2s ease;
        pointer-events: none;
        opacity: 0;
        z-index: 0;
      }

      .nav-item {
        display: inline-flex;
        align-items: center;
        gap: 6px;
        padding: 6px 14px;
        color: #94a3b8;
        font-size: 12.5px;
        font-weight: 600;
        text-decoration: none;
        border-radius: 9999px;
        position: relative;
        z-index: 1;
        transition: color 0.18s ease;
      }

      .nav-item:hover {
        color: #f8fafc;
      }

      .nav-item.active {
        color: #00d4ff;
        font-weight: 700;
      }

      /* Global Transitions.dev Skeleton Shimmer & Specular Card Hover */
      @keyframes shShimmer {
        0% { background-position: -200% 0; }
        100% { background-position: 200% 0; }
      }
      .sh-skeleton {
        background: linear-gradient(90deg, rgba(255,255,255,0.03) 25%, rgba(255,255,255,0.08) 50%, rgba(255,255,255,0.03) 75%);
        background-size: 200% 100%;
        animation: shShimmer 1.4s infinite linear;
        border-radius: 6px;
      }
      @media (prefers-reduced-motion: reduce) {
        .nav-sliding-pill, .sh-skeleton { transition: none !important; animation: none !important; }
      }

      .shell-networth-val {
        font-family: var(--font-mono);
        font-size: 13.5px;
        font-weight: 700;
        color: var(--text-bright);
        font-variant-numeric: tabular-nums;
      }

      .shell-mode-pill {
        font-family: var(--font-mono);
        font-size: 10px;
        font-weight: 700;
        padding: 3px 9px;
        border-radius: 9999px;
        background: var(--gold-soft);
        color: var(--gold);
        border: 1px solid var(--gold-border);
      }

      /* Sidebar Drawer */
      #app-sidebar {
        position: fixed;
        top: 0;
        bottom: 0;
        left: 0;
        width: 290px;
        max-width: 86vw;
        background: var(--bg-drawer);
        border-right: 1px solid var(--border-subtle);
        transform: translateX(-100%);
        transition: transform 0.25s cubic-bezier(0.16, 1, 0.3, 1);
        z-index: 9999;
        display: flex;
        flex-direction: column;
        overflow: hidden;
        user-select: none;
      }

      #app-sidebar.sidebar-open {
        transform: translateX(0);
        box-shadow: var(--shadow-elevated);
      }

      #app-sidebar-overlay {
        display: none;
        position: fixed;
        inset: 0;
        background: var(--bg-backdrop);
        z-index: 9990;
      }

      #app-sidebar-overlay.active { display: block; }

      .sh-sidebar-head {
        padding: 14px;
        border-bottom: 1px solid var(--border-subtle);
        display: flex;
        align-items: center;
        justify-content: space-between;
      }

      .sh-brand-name {
        font-weight: 800;
        font-size: 14px;
        color: var(--text-bright);
        display: flex;
        align-items: center;
        gap: 6px;
      }

      .sh-brand-sub {
        font-size: 11px;
        color: var(--text-dim);
      }

      .wise-cta-pill {
        display: flex;
        align-items: center;
        justify-content: center;
        gap: 8px;
        width: 100%;
        height: 38px;
        border-radius: 9999px;
        background: var(--wise-green);
        color: var(--wise-forest);
        font-weight: 700;
        font-size: 13px;
        text-decoration: none;
        transition: background-color 0.15s ease, transform 0.12s ease;
      }

      .wise-cta-pill:hover {
        background: var(--wise-green-hover);
      }

      .sh-theme-btn {
        display: flex;
        align-items: center;
        justify-content: center;
        gap: 8px;
        width: 100%;
        height: 36px;
        border-radius: 9999px;
        background: var(--bg-card-subtle);
        color: var(--text-normal);
        border: 1px solid var(--border-subtle);
        font-size: 12.5px;
        font-weight: 600;
        cursor: pointer;
      }

      .sh-sec-title {
        padding: 8px 14px 4px 14px;
        font-size: 10.5px;
        color: var(--text-dim);
        font-weight: 700;
      }

      .sh-scroll {
        flex: 1;
        overflow-y: auto;
        min-height: 0;
        padding: 6px 0;
      }

      .sh-link {
        display: flex;
        align-items: center;
        gap: 10px;
        width: 100%;
        padding: 9px 12px;
        font-size: 13px;
        font-weight: 600;
        color: var(--text-normal);
        text-decoration: none;
        border-radius: 9999px;
        transition: background-color 0.12s ease, color 0.12s ease;
      }

      .sh-link:hover {
        color: var(--text-bright);
        background: var(--bg-card-subtle);
      }

      .sh-link.active {
        color: var(--wise-forest);
        background: var(--wise-green);
        font-weight: 700;
      }

      .sh-vital-item {
        display: flex;
        align-items: center;
        gap: 8px;
        background: var(--bg-card-subtle);
        padding: 7px 10px;
        border-radius: 10px;
        border: 1px solid var(--border-subtle);
      }

      .sh-vital-dot {
        width: 7px;
        height: 7px;
        border-radius: 9999px;
        background: var(--green);
        display: inline-block;
        flex-shrink: 0;
      }

      .sh-vital-label {
        font-size: 11px;
        color: var(--text-normal);
      }

      .sh-vital-state {
        margin-left: auto;
        font-family: var(--font-mono);
        font-size: 10px;
        font-weight: 700;
        color: var(--green);
      }

      .sh-sidebar-foot {
        padding: 12px 14px;
        border-top: 1px solid var(--border-subtle);
        background: var(--bg-card-subtle);
        display: flex;
        flex-direction: column;
        gap: 4px;
      }

      
      .mobile-app-shortcut {
        display: none;
        align-items: center;
        padding: 4px 10px;
        border-radius: 9999px;
        background: var(--wise-green);
        color: var(--wise-forest);
        font-size: 11px;
        font-weight: 700;
        text-decoration: none;
      }
      @media (max-width: 900px) {
        .mobile-app-shortcut { display: inline-flex; }
      }

      @media (max-width: 900px) {
        .desktop-nav,
        .desktop-only { display: none !important; }
        .shell-header-bar { padding: 0 10px !important; }
      }
    `;
    document.head.appendChild(styleEl);
    document.body.prepend(headerEl);

    mountSidebar(activePage);

    // Initialize Sliding Nav Indicator (transitions.dev style GPU glide)
    (function initSlidingNav() {
      const nav = document.getElementById("shell-desktop-nav");
      const pill = document.getElementById("nav-sliding-pill");
      if (!nav || !pill) return;
      const links = Array.from(nav.querySelectorAll(".nav-item"));
      const activeLink = nav.querySelector(".nav-item.active") || links[0];
      function moveTo(el) {
        if (!el) return;
        const nr = nav.getBoundingClientRect();
        const er = el.getBoundingClientRect();
        if (er.width <= 0) return;
        pill.style.width = er.width + "px";
        pill.style.transform = "translateX(" + (er.left - nr.left) + "px)";
        pill.style.opacity = "1";
      }
      requestAnimationFrame(function () { moveTo(activeLink); });
      window.addEventListener("resize", function () { moveTo(activeLink); });
      links.forEach(function (a) {
        a.addEventListener("mouseenter", function () { moveTo(a); });
      });
      nav.addEventListener("mouseleave", function () { moveTo(activeLink); });
    })();

    window.updateShellNetWorth = function (bal) {
      const networthEl = document.getElementById("shell-networth");
      if (networthEl && bal !== undefined && bal !== null) {
        networthEl.textContent = "$" + Number(bal).toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
      }
    };

    window.addEventListener("unified-state-updated", function (e) {
      if (e && e.detail) {
        const bal = e.detail.virtual_balance !== undefined ? e.detail.virtual_balance : (e.detail.consolidated_balance || 20000);
        window.updateShellNetWorth(bal);
      }
    });

    async function syncVitals() {
      try {
        const res = await fetch("/api/sandbox/unified-state");
        if (res.ok) {
          const data = await res.json();
          const bal = data.virtual_balance !== undefined ? data.virtual_balance : (data.consolidated_balance || data.unified_balance || 20000);
          window.updateShellNetWorth(bal);
          setVitalDot("hermes", "ok");
          setVitalDot("okx", "ok");
          setVitalDot("db", "ok");
        }
      } catch (e) {
        setVitalDot("hermes", "warn");
      }
    }
    syncVitals();
    setInterval(syncVitals, 3000);
  }

  window.mountLamborghiniShell = mountHeader;
  window.mountWiseShell = mountHeader;
  window.mount1CryptenShell = mountHeader;
})();
