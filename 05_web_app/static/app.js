/* RF & Telecom Concept Studio — Dual AI Brain, 4-Port Touchstone Analyzer, Workspaces & Obsidian Gold UI (Zero-CDN) */

(() => {
  "use strict";

  const THEME_STORAGE_KEY = "rf_studio_theme";
  const SIDEBAR_STORAGE_KEY = "rf_studio_sidebar_collapsed";
  const BYOK_STORAGE_KEY = "rf_studio_byok_keys";
  const CANVAS_WIDTH_STORAGE_KEY = "rf_studio_canvas_width_pct";
  const PRO_CODE_STORAGE_KEY = "rf_studio_pro_code";
  const PRO_CODE_COOKIE_KEY = "rf_pro_code";
  const PRO_EMAIL_STORAGE_KEY = "rf_pro_email";
  const PRO_COOKIE_MAX_AGE_90D = 90 * 86400;
  const PRO_COOKIE_MAX_AGE_24H = 24 * 3600;
  const PROVIDER_STORAGE_KEY = "rf_studio_ai_provider";
  const MODEL_STORAGE_KEY = "rf_studio_ai_model";
  const ACTIVE_PROJECT_STORAGE_KEY = "rf_studio_active_project";
  const RECENT_SLUGS_STORAGE_KEY = "rf_studio_recent_slugs";

  const PROVIDER_MODELS = {
    gemini: ["gemini-3.5-flash-lite", "gemini-3.5-flash", "gemini-3.5-pro"],
    openai: ["gpt-4o", "gpt-4o-mini", "o3-mini"],
  };

  const DEFAULT_PROJECT_TEMPLATES = [
    {
      id: "tpl_5g_mimo_3_5ghz",
      name: "5G MIMO 3.5 GHz",
      description:
        "Sub-6 GHz n78 2x2 / 4x4 MIMO microstrip patch array with DGS dumbbell decoupling for high inter-port isolation and low ECC.",
      substrate: "Rogers RO4350B (εr=3.66, tanδ=0.0037, h=0.762 mm)",
      target_band: "3.3–3.8 GHz (5G NR n78, f0=3.5 GHz)",
      solver: "Ansys HFSS",
      instructions:
        "Design for 3.5 GHz (5G NR n78) with |S11| <= -10 dB across 3.4–3.6 GHz, mutual coupling |S21| <= -20 dB, and ECC < 0.05. Always account for RO4350B dispersion, 50 Ω inset-feed matching, and lambda/4 radiation box clearance.",
    },
    {
      id: "tpl_xband_waveguide",
      name: "X-Band Waveguide",
      description:
        "WR-90 rectangular waveguide TE10 mode design, coax-to-waveguide launches, and aperture/horn transitions across 8.2–12.4 GHz.",
      substrate: "Air-Filled WR-90 Copper/Aluminum (a=22.86 mm, b=10.16 mm)",
      target_band: "8.2–12.4 GHz (X-Band WR-90, fc10=6.557 GHz)",
      solver: "Ansys HFSS",
      instructions:
        "Maintain unimodal TE10 propagation (fc10 = 6.557 GHz, fc20 = 13.114 GHz) in WR-90 geometry. Use wave ports with explicit E-field integration lines, de-embed reference planes to discontinuities, and track guide wavelength and wall loss.",
    },
    {
      id: "tpl_hfss_pyaedt_automation",
      name: "HFSS PyAEDT Automation",
      description:
        "Scriptable Ansys HFSS DrivenModal workflows with parameterized geometry, Optimetrics sweeps, and automated Touchstone (.s2p/.s4p) export via PyAEDT.",
      substrate: "Rogers RT/duroid 5880 (εr=2.20, tanδ=0.0009, h=1.575 mm)",
      target_band: "2.4 GHz / 10 GHz / 28 GHz Parametric",
      solver: "Ansys HFSS (PyAEDT)",
      instructions:
        "Generate clean, PEP8, ast-valid PyAEDT (ansys.aedt.core.Hfss) scripts with named project variables, MaxDeltaS <= 0.01 adaptive convergence, interpolating frequency sweeps, and reproducible Touchstone S-parameter export.",
    },
  ];

  const SKILL_DEFAULT_PROMPTS = {
    hfss_pyaedt:
      "Generate a 3.5 GHz 5G n78 inset-fed microstrip patch PyAEDT HFSS script on Rogers RO4350B with Optimetrics sweep",
    deep_research:
      "Compare Rogers RO4350B vs RT/duroid 5880 vs FR-4 substrate trade-offs for 3.5 GHz 5G MIMO patch antennas",
    pyaedt_wizard:
      "Validate PyAEDT Ansys HFSS 2024.2 environment, license connectivity, wave ports, and radiation boundary checklist",
    touchstone_postproc:
      "Generate a Python Touchstone .s2p/.s4p batch post-processor plotting S11, S21/S31/S41, VSWR, ECC, and Diversity Gain",
    smith_lmatch_stub:
      "Synthesize L-section lumped matching network and single open microstrip stub at 2.45 GHz for load 28 + j19 ohms",
  };

  const DS_COLOR_TOKENS = [
    { token: "--bg", label: "Canvas Background" },
    { token: "--surface", label: "Surface Primary" },
    { token: "--surface-elev", label: "Surface Elevated" },
    { token: "--border", label: "Subtle Border" },
    { token: "--text", label: "Primary Ink" },
    { token: "--text-muted", label: "Muted Ink" },
    { token: "--accent", label: "Brand Gold Accent" },
    { token: "--accent-strong", label: "Gold Highlight" },
    { token: "--accent-hover", label: "Gold Hover" },
    { token: "--rf-s11", label: "RF Trace S11" },
    { token: "--rf-s21", label: "RF Trace S21" },
    { token: "--rf-s31", label: "RF Trace S31" },
    { token: "--rf-s41", label: "RF Trace S41" },
  ];

  const DS_RF_TOKENS = [
    { token: "--rf-s11", label: "|S11| Return Loss" },
    { token: "--rf-s21", label: "|S21| Port 1–2" },
    { token: "--rf-s31", label: "|S31| Port 1–3" },
    { token: "--rf-s41", label: "|S41| Port 1–4" },
    { token: "--rf-matched", label: "L-Matched |S11|" },
  ];

  const SUGGESTION_CARDS = [
    {
      title: "TE10 Rectangular Waveguide Mode",
      query: "TE10 rectangular waveguide mode",
      subtitle: "WR-90 cutoff frequency, guide wavelength λ_g, wave impedance Z_TE & E_y field",
      tag: "waveguide_te10",
      icon: "waveguide",
    },
    {
      title: "Smith Chart Stub Matching",
      query: "Smith chart stub matching",
      subtitle: "Γ-plane trajectory, g=1 admittance circle rotation & shunt stub length",
      tag: "smith_stub_matching",
      icon: "smith",
    },
    {
      title: "5G MIMO DGS Isolation",
      query: "5G MIMO DGS isolation",
      subtitle: "3.5 GHz n78 dual-patch mutual coupling |S21|, DGS stopband & ECC",
      tag: "mimo_dgs_isolation",
      icon: "mimo",
    },
    {
      title: "Phased Array Beam Steering",
      query: "Phased array beam steering",
      subtitle: "Uniform linear array factor, progressive phase shift Δφ & grating lobes",
      tag: "phased_array_steering",
      icon: "array",
    },
  ];

  const EXPORT_BUTTONS = [
    { key: "pdf", label: "Export PDF", building: "Building PDF...", aria: "Export study guide as PDF" },
    { key: "docx", label: "Export DOCX", building: "Building DOCX...", aria: "Export study guide as Word DOCX" },
    { key: "video", label: "Export 60fps Video", building: "Rendering 60fps Video...", aria: "Export 60fps animated motion video" },
    { key: "csv", label: "Export Anki CSV", building: "Building Anki CSV...", aria: "Export cue cards as Anki CSV" },
    { key: "copy_md", label: "Copy Markdown", building: "Copying...", aria: "Copy Markdown notes to clipboard" },
  ];

  const TIER_LABELS = {
    free: "Free",
    pro: "Pro",
  };

  const MAX_CHAT_FILES = 5;
  const MAX_CHAT_FILE_BYTES = 10 * 1024 * 1024;
  const BLOCKED_CHAT_EXTS = new Set([
    ".exe", ".bat", ".cmd", ".sh", ".dll", ".msi", ".com", ".scr", ".ps1", ".so", ".dylib", ".apk", ".app", ".jar",
  ]);
  const IMAGE_CHAT_EXTS = new Set([".png", ".jpg", ".jpeg", ".webp", ".gif", ".bmp"]);
  const ALLOWED_CHAT_EXTS = new Set([
    ".png", ".jpg", ".jpeg", ".webp", ".gif", ".bmp",
    ".pdf", ".docx", ".txt", ".md", ".csv", ".xlsx", ".json",
    ".py", ".m", ".c", ".cpp", ".h", ".v", ".sv", ".vbs", ".yaml", ".yml",
    ".s1p", ".s2p", ".s4p",
  ]);

  const state = {
    theme: "dark",
    sidebarCollapsed: false,
    devMode: false,
    activeTier: "pro",
    proAccess: null,
    proCode: "",
    proEmail: "",
    authUser: null,
    authInfo: null,
    authMode: "login",
    pendingUpgradePlanAfterAuth: null,
    billingStatus: null,
    expiryToastShown: false,
    proPlanOption: "standard",
    selectedCollegeName: "",
    collegeSearchTimer: null,
    emailVerifyTimer: null,
    ownerUpiId: "",
    upiConfigured: false,
    tiers: {},
    quota: null,
    byokKeys: { gemini: "", openai: "", groq: "", openrouter: "" },
    geminiStatus: { configured: false, active_provider: "offline", model: "gemini-3.5-flash-lite" },
    aiProvider: "gemini",
    aiModel: "gemini-3.5-flash-lite",
    availableModels: {
      gemini: PROVIDER_MODELS.gemini.slice(),
      openai: PROVIDER_MODELS.openai.slice(),
    },
    noticeDismissed: false,
    mobileBannerDismissed: false,
    aiMode: "fast",
    activeWorkspace: "chat",
    activeProjectId: "",
    projects: [],
    projectTemplates: DEFAULT_PROJECT_TEMPLATES.slice(),
    projectStorageBackend: "local",
    inspectedProjectId: "",
    skillsData: { skills: [], custom_skills: [], toggles: {}, unlocked: true },
    superModelsData: { total: 32, categories: [], models: [], unlocked: true },
    superModelCategory: "all",
    superModelSearch: "",
    plugins: [],
    collapsedPlugins: new Set(),
    webhookValidation: null,
    topics: [],
    presets: [],
    localRecentSlugs: [],
    activeSlug: null,
    activeDetail: null,
    chatHistory: [],
    canvasOpen: false,
    canvasTab: "motion",
    canvasFullscreen: false,
    canvasWidthPct: 54,
    generating: false,
    buildingFormats: new Set(),
    progressTimer: null,
    toastTimer: null,
    cueFilter: "all",
    flippedCards: new Set(),
    rfAnalysis: null,
    rfHoverIdx: -1,
    lmatchAnimPhase: 0,
    lmatchAnimRaf: null,
    designSystemRaf: null,
    rfHoverRaf: null,
    motionPausedByShell: false,
    skillRun: null,
    pendingFiles: [],
    pastedImgCounter: 0,
  };

  const el = {
    sidebar: document.getElementById("sidebar"),
    sidebarToggleBtn: document.getElementById("sidebarToggleBtn"),
    sidebarBackdrop: document.getElementById("sidebarBackdrop"),
    mobileMenuBtn: document.getElementById("mobileMenuBtn"),
    newConceptBtn: document.getElementById("newConceptBtn"),
    sidebarNav: document.getElementById("sidebarNav"),
    navProjectsCount: document.getElementById("navProjectsCount"),
    navSkillsCount: document.getElementById("navSkillsCount"),
    recentCount: document.getElementById("recentCount"),
    recentList: document.getElementById("recentList"),
    plansBtn: document.getElementById("plansBtn"),
    sidebarTierPill: document.getElementById("sidebarTierPill"),
    byokSettingsBtn: document.getElementById("byokSettingsBtn"),
    byokStatusDot: document.getElementById("byokStatusDot"),
    themeToggleBtn: document.getElementById("themeToggleBtn"),
    themeIcon: document.getElementById("themeIcon"),
    themeLabel: document.getElementById("themeLabel"),
    chatPane: document.getElementById("chatPane"),
    modeBadge: document.getElementById("modeBadge"),
    quotaBadge: document.getElementById("quotaBadge"),
    devTierSwitcher: document.getElementById("devTierSwitcher"),
    devTierSelect: document.getElementById("devTierSelect"),
    headerPlansBtn: document.getElementById("headerPlansBtn"),
    headerTierText: document.getElementById("headerTierText"),
    headerAuthBtn: document.getElementById("headerAuthBtn"),
    headerUserChip: document.getElementById("headerUserChip"),
    headerUserAvatar: document.getElementById("headerUserAvatar"),
    headerUserName: document.getElementById("headerUserName"),
    sidebarProfileCard: document.getElementById("sidebarProfileCard"),
    sidebarProfileAvatar: document.getElementById("sidebarProfileAvatar"),
    sidebarProfileName: document.getElementById("sidebarProfileName"),
    sidebarProfileEmail: document.getElementById("sidebarProfileEmail"),
    sidebarProfileTierBadge: document.getElementById("sidebarProfileTierBadge"),
    sidebarSignOutBtn: document.getElementById("sidebarSignOutBtn"),
    authModal: document.getElementById("authModal"),
    authModalTitle: document.getElementById("authModalTitle"),
    authModalSub: document.getElementById("authModalSub"),
    closeAuthModalBtn: document.getElementById("closeAuthModalBtn"),
    cancelAuthModalBtn: document.getElementById("cancelAuthModalBtn"),
    authErrorBox: document.getElementById("authErrorBox"),
    authForm: document.getElementById("authForm"),
    authNameGroup: document.getElementById("authNameGroup"),
    authNameInput: document.getElementById("authNameInput"),
    authEmailInput: document.getElementById("authEmailInput"),
    authPasswordInput: document.getElementById("authPasswordInput"),
    authSkipToUpiBtn: document.getElementById("authSkipToUpiBtn"),
    authSubmitBtn: document.getElementById("authSubmitBtn"),
    headerCanvasBtn: document.getElementById("headerCanvasBtn"),
    headerCanvasBtnText: document.getElementById("headerCanvasBtnText"),
    mobileDesktopBanner: document.getElementById("mobileDesktopBanner"),
    dismissMobileBannerBtn: document.getElementById("dismissMobileBannerBtn"),
    apiFallbackBanner: document.getElementById("apiFallbackBanner"),
    dismissApiNoticeBtn: document.getElementById("dismissApiNoticeBtn"),
    proExpiryBanner: document.getElementById("proExpiryBanner"),
    proExpiryText: document.getElementById("proExpiryText"),
    proExpiryRenewBtn: document.getElementById("proExpiryRenewBtn"),
    dismissProExpiryBtn: document.getElementById("dismissProExpiryBtn"),
    chatScroll: document.getElementById("chatScroll"),
    welcomeScreen: document.getElementById("welcomeScreen"),
    suggestionGrid: document.getElementById("suggestionGrid"),
    chatThread: document.getElementById("chatThread"),
    userPromptBubble: document.getElementById("userPromptBubble"),
    initialThinkingSlot: document.getElementById("initialThinkingSlot"),
    assistantTurn: document.getElementById("assistantTurn"),
    responseTitle: document.getElementById("responseTitle"),
    responseMeta: document.getElementById("responseMeta"),
    openCanvasChip: document.getElementById("openCanvasChip"),
    openCanvasChipText: document.getElementById("openCanvasChipText"),
    initialDeepMarkdown: document.getElementById("initialDeepMarkdown"),
    initialCitationsSlot: document.getElementById("initialCitationsSlot"),
    initialDownloadCards: document.getElementById("initialDownloadCards"),
    sectionNav: document.getElementById("sectionNav"),
    secIntuition: document.getElementById("sec-intuition"),
    secMath: document.getElementById("sec-math"),
    secHfss: document.getElementById("sec-hfss"),
    secCues: document.getElementById("sec-cues"),
    initialExportToolbar: document.getElementById("initialExportToolbar"),
    followupTurns: document.getElementById("followupTurns"),
    generatingTurn: document.getElementById("generatingTurn"),
    genCardTitle: document.getElementById("genCardTitle"),
    wsProjects: document.getElementById("wsProjects"),
    wsSkills: document.getElementById("wsSkills"),
    wsPlugins: document.getElementById("wsPlugins"),
    wsDesign: document.getElementById("wsDesign"),
    projectsBackendBadge: document.getElementById("projectsBackendBadge"),
    newProjectBtn: document.getElementById("newProjectBtn"),
    activeProjectBanner: document.getElementById("activeProjectBanner"),
    projectTemplatesRow: document.getElementById("projectTemplatesRow"),
    projectsGrid: document.getElementById("projectsGrid"),
    projectDetailDrawer: document.getElementById("projectDetailDrawer"),
    skillsTierBadge: document.getElementById("skillsTierBadge"),
    addCustomSkillBtn: document.getElementById("addCustomSkillBtn"),
    superModelsFreeBanner: document.getElementById("superModelsFreeBanner"),
    superModelsUpgradeBtn: document.getElementById("superModelsUpgradeBtn"),
    superModelsCount: document.getElementById("superModelsCount"),
    superModelsSearchInput: document.getElementById("superModelsSearchInput"),
    superModelsCategoryBar: document.getElementById("superModelsCategoryBar"),
    superModelsGrid: document.getElementById("superModelsGrid"),
    builtinSkillsCount: document.getElementById("builtinSkillsCount"),
    builtinSkillsGrid: document.getElementById("builtinSkillsGrid"),
    customSkillsCount: document.getElementById("customSkillsCount"),
    customSkillsGrid: document.getElementById("customSkillsGrid"),
    refreshPluginsBtn: document.getElementById("refreshPluginsBtn"),
    pluginsGrid: document.getElementById("pluginsGrid"),
    dsThemePill: document.getElementById("dsThemePill"),
    dsThemeToggleBtn: document.getElementById("dsThemeToggleBtn"),
    dsSwatchGrid: document.getElementById("dsSwatchGrid"),
    dsRfPaletteGrid: document.getElementById("dsRfPaletteGrid"),
    dsChartPreviewCanvas: document.getElementById("dsChartPreviewCanvas"),
    dsDemoPrimaryBtn: document.getElementById("dsDemoPrimaryBtn"),
    dsDemoSecondaryBtn: document.getElementById("dsDemoSecondaryBtn"),
    promptDock: document.getElementById("promptDock"),
    chatDropOverlay: document.getElementById("chatDropOverlay"),
    attachmentPreviewTray: document.getElementById("attachmentPreviewTray"),
    progressTray: document.getElementById("progressTray"),
    errorBanner: document.getElementById("errorBanner"),
    errorBannerText: document.getElementById("errorBannerText"),
    errorBannerByokBtn: document.getElementById("errorBannerByokBtn"),
    dismissErrorBannerBtn: document.getElementById("dismissErrorBannerBtn"),
    modelSelectDropdown: document.getElementById("modelSelectDropdown"),
    activeProjectChip: document.getElementById("activeProjectChip"),
    promptForm: document.getElementById("promptForm"),
    promptInput: document.getElementById("promptInput"),
    sendBtn: document.getElementById("sendBtn"),
    touchstoneFileInput: document.getElementById("touchstoneFileInput"),
    attachTouchstoneBtn: document.getElementById("attachTouchstoneBtn"),
    loadSamplePatchBtn: document.getElementById("loadSamplePatchBtn"),
    loadSampleMimoBtn: document.getElementById("loadSampleMimoBtn"),
    loadSampleMimo4Btn: document.getElementById("loadSampleMimo4Btn"),
    workspace: document.getElementById("workspace"),
    canvasResizer: document.getElementById("canvasResizer"),
    canvasPanel: document.getElementById("canvasPanel"),
    canvasTitle: document.getElementById("canvasTitle"),
    canvasSubtitle: document.getElementById("canvasSubtitle"),
    canvasExportRow: document.getElementById("canvasExportRow"),
    canvasExportToolbar: document.getElementById("canvasExportToolbar"),
    canvasRefreshBtn: document.getElementById("canvasRefreshBtn"),
    canvasFullscreenBtn: document.getElementById("canvasFullscreenBtn"),
    fullscreenIcon: document.getElementById("fullscreenIcon"),
    canvasPopoutLink: document.getElementById("canvasPopoutLink"),
    canvasCloseBtn: document.getElementById("canvasCloseBtn"),
    canvasViewMotion: document.getElementById("canvasViewMotion"),
    canvasViewSmith: document.getElementById("canvasViewSmith"),
    canvasViewSkill: document.getElementById("canvasViewSkill"),
    motionFrame: document.getElementById("motionFrame"),
    motionEmptyState: document.getElementById("motionEmptyState"),
    smithFilenameBadge: document.getElementById("smithFilenameBadge"),
    showLMatchToggle: document.getElementById("showLMatchToggle"),
    exportTouchstonePyBtn: document.getElementById("exportTouchstonePyBtn"),
    exportTouchstonePdfBtn: document.getElementById("exportTouchstonePdfBtn"),
    smithEmptyState: document.getElementById("smithEmptyState"),
    smithDataContainer: document.getElementById("smithDataContainer"),
    smithZ0Label: document.getElementById("smithZ0Label"),
    smithHoverReadout: document.getElementById("smithHoverReadout"),
    sweepHoverReadout: document.getElementById("sweepHoverReadout"),
    smithCanvas: document.getElementById("smithCanvas"),
    sweepCanvas: document.getElementById("sweepCanvas"),
    smithKpiGrid: document.getElementById("smithKpiGrid"),
    lmatchReadoutCard: document.getElementById("lmatchReadoutCard"),
    skillEmptyState: document.getElementById("skillEmptyState"),
    skillResultContainer: document.getElementById("skillResultContainer"),
    skillResultTitle: document.getElementById("skillResultTitle"),
    skillFilenameBadge: document.getElementById("skillFilenameBadge"),
    copySkillCodeBtn: document.getElementById("copySkillCodeBtn"),
    downloadSkillFileBtn: document.getElementById("downloadSkillFileBtn"),
    skillVerifiedCalcsCard: document.getElementById("skillVerifiedCalcsCard"),
    skillParamsGrid: document.getElementById("skillParamsGrid"),
    skillCodeViewer: document.getElementById("skillCodeViewer"),
    skillChecklistList: document.getElementById("skillChecklistList"),
    superModelPreviewModal: document.getElementById("superModelPreviewModal"),
    closeSmPreviewModalBtn: document.getElementById("closeSmPreviewModalBtn"),
    smPreviewCloseBtn: document.getElementById("smPreviewCloseBtn"),
    smPreviewTitle: document.getElementById("smPreviewTitle"),
    smPreviewSubtitle: document.getElementById("smPreviewSubtitle"),
    smPreviewNote: document.getElementById("smPreviewNote"),
    smPreviewCalcs: document.getElementById("smPreviewCalcs"),
    smPreviewFilename: document.getElementById("smPreviewFilename"),
    smPreviewCode: document.getElementById("smPreviewCode"),
    copySmPreviewCodeBtn: document.getElementById("copySmPreviewCodeBtn"),
    smPreviewLaunchBtn: document.getElementById("smPreviewLaunchBtn"),
    plansModal: document.getElementById("plansModal"),
    closePlansModalBtn: document.getElementById("closePlansModalBtn"),
    plansGrid: document.getElementById("plansGrid"),
    checkoutStatusBox: document.getElementById("checkoutStatusBox"),
    upiPaymentSection: document.getElementById("upiPaymentSection"),
    upiPanelTitle: document.getElementById("upiPanelTitle"),
    upiPanelSub: document.getElementById("upiPanelSub"),
    upiBackBtn: document.getElementById("upiBackBtn"),
    upiAmountBadge: document.getElementById("upiAmountBadge"),
    upiQrImage: document.getElementById("upiQrImage"),
    upiIdCode: document.getElementById("upiIdCode"),
    copyUpiIdBtn: document.getElementById("copyUpiIdBtn"),
    upiDeepLinkBtn: document.getElementById("upiDeepLinkBtn"),
    upiPaymentForm: document.getElementById("upiPaymentForm"),
    studentCollegeGroup: document.getElementById("studentCollegeGroup"),
    upiCollegeInput: document.getElementById("upiCollegeInput"),
    collegeAutocompleteList: document.getElementById("collegeAutocompleteList"),
    upiEmailLabel: document.getElementById("upiEmailLabel"),
    upiEmailInput: document.getElementById("upiEmailInput"),
    upiEmailHint: document.getElementById("upiEmailHint"),
    upiUtrInput: document.getElementById("upiUtrInput"),
    studentProofGroup: document.getElementById("studentProofGroup"),
    upiProofInput: document.getElementById("upiProofInput"),
    upiSubmitBtn: document.getElementById("upiSubmitBtn"),
    restoreProBox: document.getElementById("restoreProBox"),
    restoreProForm: document.getElementById("restoreProForm"),
    restoreProInput: document.getElementById("restoreProInput"),
    restoreProBtn: document.getElementById("restoreProBtn"),
    redeemProStrip: document.getElementById("redeemProStrip"),
    redeemCodeForm: document.getElementById("redeemCodeForm"),
    redeemCodeInput: document.getElementById("redeemCodeInput"),
    redeemCodeBtn: document.getElementById("redeemCodeBtn"),
    redeemActiveNote: document.getElementById("redeemActiveNote"),
    byokModal: document.getElementById("byokModal"),
    closeByokModalBtn: document.getElementById("closeByokModalBtn"),
    byokForm: document.getElementById("byokForm"),
    byokGeminiInput: document.getElementById("byokGeminiInput"),
    byokOpenAIInput: document.getElementById("byokOpenAIInput"),
    byokGroqInput: document.getElementById("byokGroqInput"),
    byokOpenRouterInput: document.getElementById("byokOpenRouterInput"),
    clearByokBtn: document.getElementById("clearByokBtn"),
    projectModal: document.getElementById("projectModal"),
    projectModalTitle: document.getElementById("projectModalTitle"),
    closeProjectModalBtn: document.getElementById("closeProjectModalBtn"),
    cancelProjectModalBtn: document.getElementById("cancelProjectModalBtn"),
    projectForm: document.getElementById("projectForm"),
    projectIdInput: document.getElementById("projectIdInput"),
    projectNameInput: document.getElementById("projectNameInput"),
    projectDescInput: document.getElementById("projectDescInput"),
    projectSubstrateInput: document.getElementById("projectSubstrateInput"),
    projectBandInput: document.getElementById("projectBandInput"),
    projectSolverInput: document.getElementById("projectSolverInput"),
    projectInstructionsInput: document.getElementById("projectInstructionsInput"),
    saveProjectBtn: document.getElementById("saveProjectBtn"),
    skillBuilderModal: document.getElementById("skillBuilderModal"),
    skillBuilderTitle: document.getElementById("skillBuilderTitle"),
    closeSkillModalBtn: document.getElementById("closeSkillModalBtn"),
    cancelSkillModalBtn: document.getElementById("cancelSkillModalBtn"),
    skillBuilderForm: document.getElementById("skillBuilderForm"),
    skillEditIdInput: document.getElementById("skillEditIdInput"),
    skillNameInput: document.getElementById("skillNameInput"),
    skillDescInput: document.getElementById("skillDescInput"),
    skillKeywordsInput: document.getElementById("skillKeywordsInput"),
    skillInstructionsInput: document.getElementById("skillInstructionsInput"),
    skillEnabledInput: document.getElementById("skillEnabledInput"),
    saveSkillBtn: document.getElementById("saveSkillBtn"),
    toastBanner: document.getElementById("toastBanner"),
  };

  // ---------------------------------------------------------------------------
  // Utilities & Safe Inline SVGs (Zero External URLs)
  // ---------------------------------------------------------------------------
  function escapeHtml(val) {
    if (val === null || val === undefined) return "";
    return String(val)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  }

  function isSafeWebUrl(rawUrl) {
    if (!rawUrl || typeof rawUrl !== "string") return false;
    const trimmed = rawUrl.trim();
    const prefixHttp = "http:" + "//";
    const prefixHttps = "https:" + "//";
    return trimmed.startsWith(prefixHttps) || trimmed.startsWith(prefixHttp);
  }

  function getCssToken(varName, fallback) {
    try {
      const val = window.getComputedStyle(document.documentElement).getPropertyValue(varName).trim();
      return val || fallback;
    } catch (_err) {
      return fallback;
    }
  }

  function colorToHex(rawColor) {
    const clean = (rawColor || "").trim();
    if (!clean) return "#000000";
    if (/^#[0-9a-f]{6}$/i.test(clean)) return clean.toUpperCase();
    if (/^#[0-9a-f]{3}$/i.test(clean)) {
      return (
        "#" +
        clean[1] +
        clean[1] +
        clean[2] +
        clean[2] +
        clean[3] +
        clean[3]
      ).toUpperCase();
    }
    const rgbMatch = clean.match(/rgba?\(\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)/i);
    if (rgbMatch) {
      const toHex = (n) => Math.max(0, Math.min(255, Number(n))).toString(16).padStart(2, "0");
      return `#${toHex(rgbMatch[1])}${toHex(rgbMatch[2])}${toHex(rgbMatch[3])}`.toUpperCase();
    }
    return clean;
  }

  function formatDomain(domain) {
    if (!domain) return "RF Systems";
    return String(domain)
      .replace(/_/g, " ")
      .replace(/\b\w/g, (ch) => ch.toUpperCase());
  }

  function formatDifficulty(diff) {
    if (!diff) return "Core";
    return String(diff)
      .replace(/_/g, " ")
      .replace(/\b\w/g, (ch) => ch.toUpperCase());
  }

  function formatSize(bytes) {
    if (!bytes || bytes <= 0) return "";
    if (bytes < 1024) return `${bytes} B`;
    if (bytes < 1024 * 1024) return `${Math.round(bytes / 1024)} KB`;
    return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
  }

  function sunSvg() {
    return (
      '<svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">' +
      '<circle cx="12" cy="12" r="4"/>' +
      '<line x1="12" y1="2" x2="12" y2="4"/><line x1="12" y1="20" x2="12" y2="22"/>' +
      '<line x1="4.93" y1="4.93" x2="6.34" y2="6.34"/><line x1="17.66" y1="17.66" x2="19.07" y2="19.07"/>' +
      '<line x1="2" y1="12" x2="4" y2="12"/><line x1="20" y1="12" x2="22" y2="12"/>' +
      '<line x1="4.93" y1="19.07" x2="6.34" y2="17.66"/><line x1="17.66" y1="6.34" x2="19.07" y2="4.93"/>' +
      "</svg>"
    );
  }

  function moonSvg() {
    return (
      '<svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">' +
      '<path d="M21 12.79A9 9 0 1 1 11.21 3 7 7 0 0 0 21 12.79z"/>' +
      "</svg>"
    );
  }

  function sparkleSvg(size) {
    const s = size || 16;
    return (
      `<svg viewBox="0 0 24 24" width="${s}" height="${s}" fill="currentColor" aria-hidden="true">` +
      '<path d="M12 2l2.2 6.8L21 11l-6.8 2.2L12 20l-2.2-6.8L3 11l6.8-2.2L12 2z"/>' +
      "</svg>"
    );
  }

  function chevronSvg() {
    return (
      '<svg class="thinking-chevron" viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">' +
      '<polyline points="6 9 12 15 18 9"/>' +
      "</svg>"
    );
  }

  function chatItemSvg() {
    return (
      '<svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">' +
      '<path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z"/>' +
      "</svg>"
    );
  }

  function downloadSvg() {
    return (
      '<svg viewBox="0 0 24 24" width="13" height="13" fill="none" stroke="currentColor" stroke-width="2.1" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">' +
      '<path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/>' +
      '<polyline points="7 10 12 15 17 10"/>' +
      '<line x1="12" y1="15" x2="12" y2="3"/>' +
      "</svg>"
    );
  }

  function copySvg() {
    return (
      '<svg viewBox="0 0 24 24" width="13" height="13" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">' +
      '<rect x="9" y="9" width="13" height="13" rx="2"/>' +
      '<path d="M5 15H4a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2h9a2 2 0 0 1 2 2v1"/>' +
      "</svg>"
    );
  }

  function suggestionSvg(kind) {
    if (kind === "waveguide") {
      return (
        '<svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">' +
        '<rect x="3" y="5" width="18" height="14" rx="2"/>' +
        '<path d="M3 12c3-5 6-5 9 0s6 5 9 0"/>' +
        "</svg>"
      );
    }
    if (kind === "smith") {
      return (
        '<svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="2">' +
        '<circle cx="12" cy="12" r="9"/>' +
        '<circle cx="15" cy="12" r="5"/>' +
        '<line x1="3" y1="12" x2="21" y2="12"/>' +
        "</svg>"
      );
    }
    if (kind === "mimo") {
      return (
        '<svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round">' +
        '<rect x="3" y="6" width="6" height="12" rx="1.5"/>' +
        '<rect x="15" y="6" width="6" height="12" rx="1.5"/>' +
        '<line x1="12" y1="4" x2="12" y2="20" stroke-dasharray="2 3"/>' +
        "</svg>"
      );
    }
    return (
      '<svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round">' +
      '<path d="M12 20V8"/>' +
      '<path d="M5 13a7 7 0 0 1 14 0"/>' +
      '<path d="M8.5 16a3.5 3.5 0 0 1 7 0"/>' +
      '<circle cx="12" cy="6" r="1.5" fill="currentColor"/>' +
      "</svg>"
    );
  }

  function showToast(message, kind) {
    if (state.toastTimer) window.clearTimeout(state.toastTimer);
    el.toastBanner.className = `toast-banner ${kind || "info"}`;
    el.toastBanner.textContent = message;
    el.toastBanner.classList.remove("hidden");
    state.toastTimer = window.setTimeout(() => {
      el.toastBanner.classList.add("hidden");
    }, 4200);
  }

  function showError(msg, opts) {
    if (!msg) {
      el.errorBanner.classList.add("hidden");
      if (el.errorBannerText) el.errorBannerText.textContent = "";
      else el.errorBanner.textContent = "";
      if (el.errorBannerByokBtn) el.errorBannerByokBtn.classList.add("hidden");
      return;
    }
    if (el.errorBannerText) {
      el.errorBannerText.textContent = msg;
    } else {
      el.errorBanner.textContent = msg;
    }
    if (el.errorBannerByokBtn) {
      el.errorBannerByokBtn.classList.toggle("hidden", !(opts && opts.showByok));
    }
    el.errorBanner.classList.remove("hidden");
  }

  function surfaceAiErrorIfAny(payload) {
    if (!payload || typeof payload !== "object") return;
    const turn = payload.assistant_turn || {};
    const aiErr = String(payload.ai_error || turn.ai_error || "").trim();
    if (!aiErr) return;
    const code = String(payload.ai_error_code || turn.ai_error_code || "").trim().toLowerCase();
    const needsKeyAction =
      code === "invalid_key" ||
      code === "rate_limited" ||
      code === "missing_key" ||
      hasAnyByok();
    showError(aiErr, { showByok: needsKeyAction });
    showToast(aiErr, "error");
  }

  function autoResizePromptInput() {
    if (!el.promptInput) return;
    el.promptInput.style.height = "auto";
    const nextH = Math.min(160, Math.max(36, el.promptInput.scrollHeight));
    el.promptInput.style.height = `${nextH}px`;
    el.promptInput.style.overflowY = el.promptInput.scrollHeight > 160 ? "auto" : "hidden";
  }

  function cancelAllAnimationLoops() {
    if (state.lmatchAnimRaf) {
      window.cancelAnimationFrame(state.lmatchAnimRaf);
      state.lmatchAnimRaf = null;
    }
    if (state.designSystemRaf) {
      window.cancelAnimationFrame(state.designSystemRaf);
      state.designSystemRaf = null;
    }
    if (state.rfHoverRaf) {
      window.cancelAnimationFrame(state.rfHoverRaf);
      state.rfHoverRaf = null;
    }
  }

  function scheduleDesignSystemRender() {
    if (state.designSystemRaf) {
      window.cancelAnimationFrame(state.designSystemRaf);
      state.designSystemRaf = null;
    }
    state.designSystemRaf = window.requestAnimationFrame(() => {
      state.designSystemRaf = null;
      if (state.activeWorkspace === "design") {
        renderDesignSystem();
      }
    });
  }

  function pauseMotionFrame() {
    try {
      const doc = el.motionFrame && el.motionFrame.contentDocument;
      if (!doc) return;
      const btn = doc.getElementById("playPauseBtn");
      if (btn && btn.textContent.trim() === "Pause") {
        btn.click();
        state.motionPausedByShell = true;
      }
    } catch (_err) {
      // Ignore cross-origin or unloaded frame
    }
  }

  function resumeMotionFrame() {
    if (!state.motionPausedByShell) return;
    try {
      const doc = el.motionFrame && el.motionFrame.contentDocument;
      if (!doc) return;
      const btn = doc.getElementById("playPauseBtn");
      if (btn && btn.textContent.trim() === "Play") {
        btn.click();
      }
    } catch (_err) {
      // Ignore
    } finally {
      state.motionPausedByShell = false;
    }
  }

  function clearMotionFrame() {
    state.motionPausedByShell = false;
    if (el.canvasPopoutLink) {
      el.canvasPopoutLink.href = "#";
      el.canvasPopoutLink.classList.add("disabled");
      el.canvasPopoutLink.setAttribute("aria-disabled", "true");
    }
    if (el.motionFrame) {
      el.motionFrame.classList.remove("frame-loading");
      el.motionFrame.classList.add("hidden");
      try {
        if (el.motionFrame.getAttribute("src") && el.motionFrame.getAttribute("src") !== "about:blank") {
          el.motionFrame.src = "about:blank";
        }
      } catch (_err) {
        // Ignore
      }
    }
    if (el.motionEmptyState) {
      el.motionEmptyState.classList.remove("hidden");
    }
  }

  // ---------------------------------------------------------------------------
  // Dual AI Provider / Model Selection & BYOK Storage
  // ---------------------------------------------------------------------------
  function getModelsForProvider(provider) {
    const p = provider === "openai" ? "openai" : "gemini";
    const list = state.availableModels && state.availableModels[p];
    if (Array.isArray(list) && list.length > 0) return list;
    return PROVIDER_MODELS[p] || PROVIDER_MODELS.gemini;
  }

  function syncModelSelectorUi() {
    const prov = state.aiProvider === "openai" ? "openai" : "gemini";
    const models = getModelsForProvider(prov);
    if (!models.includes(state.aiModel)) {
      state.aiModel = prov === "openai" ? "gpt-4o-mini" : models[0];
    }

    document.querySelectorAll(".model-provider-pill").forEach((pill) => {
      const isMatch = pill.getAttribute("data-provider") === prov;
      pill.classList.toggle("active", isMatch);
      pill.setAttribute("aria-pressed", isMatch ? "true" : "false");
    });

    if (el.modelSelectDropdown) {
      el.modelSelectDropdown.innerHTML = models
        .map((m) => `<option value="${escapeHtml(m)}">${escapeHtml(m)}</option>`)
        .join("");
      el.modelSelectDropdown.value = state.aiModel;
    }
  }

  function loadModelSelection() {
    try {
      const savedProv = window.localStorage.getItem(PROVIDER_STORAGE_KEY);
      let savedModel = window.localStorage.getItem(MODEL_STORAGE_KEY);
      if (savedModel && savedModel.toLowerCase().startsWith("gemini-2.")) {
        savedModel = savedModel.toLowerCase().includes("pro") ? "gemini-3.5-pro" : "gemini-3.5-flash-lite";
      }
      state.aiProvider = savedProv === "openai" ? "openai" : "gemini";
      const models = getModelsForProvider(state.aiProvider);
      if (savedModel && models.includes(savedModel)) {
        state.aiModel = savedModel;
      } else {
        state.aiModel = state.aiProvider === "openai" ? "gpt-4o-mini" : models[0];
      }
    } catch (_err) {
      state.aiProvider = "gemini";
      state.aiModel = "gemini-3.5-flash-lite";
    }
    syncModelSelectorUi();
  }

  function saveModelSelection(provider, model) {
    state.aiProvider = provider === "openai" ? "openai" : "gemini";
    const models = getModelsForProvider(state.aiProvider);
    state.aiModel = model && models.includes(model)
      ? model
      : state.aiProvider === "openai"
      ? "gpt-4o-mini"
      : models[0];
    try {
      window.localStorage.setItem(PROVIDER_STORAGE_KEY, state.aiProvider);
      window.localStorage.setItem(MODEL_STORAGE_KEY, state.aiModel);
    } catch (_err) {
      // Ignore
    }
    syncModelSelectorUi();
  }

  function loadByokKeys() {
    try {
      const raw = window.localStorage.getItem(BYOK_STORAGE_KEY);
      if (raw) {
        const parsed = JSON.parse(raw);
        state.byokKeys = {
          gemini: (parsed.gemini || "").trim(),
          openai: (parsed.openai || "").trim(),
          groq: (parsed.groq || "").trim(),
          openrouter: (parsed.openrouter || "").trim(),
        };
      }
    } catch (_err) {
      state.byokKeys = { gemini: "", openai: "", groq: "", openrouter: "" };
    }
    syncByokUi();
  }

  function saveByokKeys(keys) {
    state.byokKeys = {
      gemini: (keys.gemini || "").trim(),
      openai: (keys.openai || "").trim(),
      groq: (keys.groq || "").trim(),
      openrouter: (keys.openrouter || "").trim(),
    };
    try {
      window.localStorage.setItem(BYOK_STORAGE_KEY, JSON.stringify(state.byokKeys));
    } catch (_err) {
      // Ignore
    }
    syncByokUi();
  }

  function hasAnyByok() {
    return Boolean(
      state.byokKeys.gemini ||
      state.byokKeys.openai ||
      state.byokKeys.groq ||
      state.byokKeys.openrouter
    );
  }

  function syncByokUi() {
    el.byokStatusDot.classList.toggle("hidden", !hasAnyByok());
    el.byokGeminiInput.value = state.byokKeys.gemini;
    if (el.byokOpenAIInput) el.byokOpenAIInput.value = state.byokKeys.openai;
    el.byokGroqInput.value = state.byokKeys.groq;
    el.byokOpenRouterInput.value = state.byokKeys.openrouter;
  }

  function getCookieValue(name) {
    try {
      const prefix = `${name}=`;
      const parts = (document.cookie || "").split(";");
      for (let i = 0; i < parts.length; i += 1) {
        const part = parts[i].trim();
        if (part.startsWith(prefix)) {
          return decodeURIComponent(part.slice(prefix.length)).trim();
        }
      }
    } catch (_err) {
      // Ignore
    }
    return "";
  }

  function setPersistentCookie(name, value, maxAgeSeconds) {
    try {
      const age = Math.max(0, Number(maxAgeSeconds) || PRO_COOKIE_MAX_AGE_90D);
      document.cookie = `${name}=${encodeURIComponent(value)}; Path=/; Max-Age=${age}; SameSite=Lax`;
    } catch (_err) {
      // Ignore
    }
  }

  function clearPersistentCookie(name) {
    try {
      document.cookie = `${name}=; Path=/; Max-Age=0; SameSite=Lax`;
    } catch (_err) {
      // Ignore
    }
  }

  function loadProCode() {
    let savedCode = "";
    let savedEmail = "";
    try {
      savedCode = (
        window.localStorage.getItem(PRO_CODE_COOKIE_KEY) ||
        window.localStorage.getItem(PRO_CODE_STORAGE_KEY) ||
        ""
      )
        .trim()
        .toUpperCase();
      savedEmail = (window.localStorage.getItem(PRO_EMAIL_STORAGE_KEY) || "").trim().toLowerCase();
    } catch (_err) {
      savedCode = "";
      savedEmail = "";
    }
    if (!savedCode) {
      savedCode = getCookieValue(PRO_CODE_COOKIE_KEY).toUpperCase();
    }
    if (!savedEmail) {
      savedEmail = getCookieValue(PRO_EMAIL_STORAGE_KEY).toLowerCase();
    }
    state.proCode = savedCode;
    state.proEmail = savedEmail;
  }

  function saveProCode(code, email, opts) {
    const cleanCode = (code || "").trim().toUpperCase();
    const hasEmailArg = typeof email === "string";
    const cleanEmail = hasEmailArg ? email.trim().toLowerCase() : state.proEmail;
    const isProv = Boolean(opts && opts.provisional);
    const maxAge = isProv ? PRO_COOKIE_MAX_AGE_24H : PRO_COOKIE_MAX_AGE_90D;

    state.proCode = cleanCode;
    if (hasEmailArg) {
      state.proEmail = cleanEmail;
    }

    try {
      if (state.proCode) {
        window.localStorage.setItem(PRO_CODE_STORAGE_KEY, state.proCode);
        window.localStorage.setItem(PRO_CODE_COOKIE_KEY, state.proCode);
        setPersistentCookie(PRO_CODE_COOKIE_KEY, state.proCode, maxAge);
      } else {
        window.localStorage.removeItem(PRO_CODE_STORAGE_KEY);
        window.localStorage.removeItem(PRO_CODE_COOKIE_KEY);
        clearPersistentCookie(PRO_CODE_COOKIE_KEY);
      }

      if (state.proEmail) {
        window.localStorage.setItem(PRO_EMAIL_STORAGE_KEY, state.proEmail);
        setPersistentCookie(PRO_EMAIL_STORAGE_KEY, state.proEmail, PRO_COOKIE_MAX_AGE_90D);
      } else if (opts && opts.clearEmail) {
        window.localStorage.removeItem(PRO_EMAIL_STORAGE_KEY);
        clearPersistentCookie(PRO_EMAIL_STORAGE_KEY);
      }
    } catch (_err) {
      // Ignore
    }
  }

  function loadActiveProjectId() {
    try {
      state.activeProjectId = (window.localStorage.getItem(ACTIVE_PROJECT_STORAGE_KEY) || "").trim();
    } catch (_err) {
      state.activeProjectId = "";
    }
  }

  function persistActiveProjectId(pid) {
    state.activeProjectId = (pid || "").trim();
    try {
      if (state.activeProjectId) {
        window.localStorage.setItem(ACTIVE_PROJECT_STORAGE_KEY, state.activeProjectId);
      } else {
        window.localStorage.removeItem(ACTIVE_PROJECT_STORAGE_KEY);
      }
    } catch (_err) {
      // Ignore
    }
  }

  function buildRequestHeaders(extraHeaders) {
    const hdrs = Object.assign({}, extraHeaders || {});
    if (state.byokKeys.gemini) hdrs["X-Gemini-Key"] = state.byokKeys.gemini;
    if (state.byokKeys.openai) hdrs["X-OpenAI-Key"] = state.byokKeys.openai;
    if (state.byokKeys.groq) hdrs["X-Groq-Key"] = state.byokKeys.groq;
    if (state.byokKeys.openrouter) hdrs["X-OpenRouter-Key"] = state.byokKeys.openrouter;
    if (state.proCode) hdrs["X-Pro-Code"] = state.proCode;
    if (state.proEmail) hdrs["X-Pro-Email"] = state.proEmail;
    if (state.devMode && state.activeTier) hdrs["X-Studio-Tier"] = state.activeTier;
    return hdrs;
  }

  async function apiFetch(url, options) {
    const opts = Object.assign({ cache: "no-store" }, options || {});
    opts.headers = buildRequestHeaders(opts.headers);
    return fetch(url, opts);
  }

  // ---------------------------------------------------------------------------
  // Safe Offline Markdown & Zero-CDN LaTeX Math Renderer
  // ---------------------------------------------------------------------------
  function extractBalancedGroup(str, openIdx) {
    if (openIdx < 0 || str[openIdx] !== "{") return null;
    let depth = 0;
    for (let i = openIdx; i < str.length; i += 1) {
      if (str[i] === "{") depth += 1;
      else if (str[i] === "}") {
        depth -= 1;
        if (depth === 0) {
          return { inner: str.slice(openIdx + 1, i), endIdx: i };
        }
      }
    }
    return null;
  }

  function replaceBalancedUnary(str, cmdPattern, replacer) {
    let out = str;
    for (let pass = 0; pass < 6; pass += 1) {
      const re = new RegExp(`\\\\(?:${cmdPattern})\\s*\\{`);
      const m = re.exec(out);
      if (!m) break;
      const openIdx = m.index + m[0].length - 1;
      const grp = extractBalancedGroup(out, openIdx);
      if (!grp) break;
      out = out.slice(0, m.index) + replacer(grp.inner) + out.slice(grp.endIdx + 1);
    }
    return out;
  }

  function replaceBalancedFrac(str, isDisplay) {
    let out = str;
    for (let pass = 0; pass < 6; pass += 1) {
      const m = /\\(?:d?frac|tfrac)\s*\{/.exec(out);
      if (!m) break;
      const numOpen = m.index + m[0].length - 1;
      const numGrp = extractBalancedGroup(out, numOpen);
      if (!numGrp) break;
      let denOpen = numGrp.endIdx + 1;
      while (denOpen < out.length && /\s/.test(out[denOpen])) denOpen += 1;
      const denGrp = extractBalancedGroup(out, denOpen);
      if (!denGrp) break;
      const numHtml = renderLatexToHtml(numGrp.inner, false);
      const denHtml = renderLatexToHtml(denGrp.inner, false);
      let rep = "";
      if (isDisplay) {
        rep = `<span class="rf-frac"><span class="rf-frac-num">${numHtml}</span><span class="rf-frac-den">${denHtml}</span></span>`;
      } else {
        const simpleNum = /^[A-Za-z0-9α-ωΑ-Ω.<>/_-]+$/.test(numHtml.replace(/<[^>]+>/g, ""))
          ? numHtml
          : `(${numHtml})`;
        const simpleDen = /^[A-Za-z0-9α-ωΑ-Ω.<>/_-]+$/.test(denHtml.replace(/<[^>]+>/g, ""))
          ? denHtml
          : `(${denHtml})`;
        rep = `${simpleNum}/${simpleDen}`;
      }
      out = out.slice(0, m.index) + rep + out.slice(denGrp.endIdx + 1);
    }
    return out;
  }

  function replaceBalancedScripts(str, markerChar, tagName) {
    let out = str;
    for (let pass = 0; pass < 8; pass += 1) {
      const idx = out.indexOf(`${markerChar}{`);
      if (idx === -1) break;
      const grp = extractBalancedGroup(out, idx + 1);
      if (!grp) break;
      out = out.slice(0, idx) + `<${tagName}>${grp.inner}</${tagName}>` + out.slice(grp.endIdx + 1);
    }
    return out;
  }

  function renderLatexToHtml(escapedTex, isDisplay = false) {
    let s = String(escapedTex || "").trim();
    if (!s) return "";

    // Strip sizing & layout modifiers
    s = s.replace(/\\(?:left|right|bigl?|bigr?|Bigl?|Bigr?|biggl?|biggr?|displaystyle|limits)\b/g, "");

    // Unwrap text/font commands before sub/superscripts so \varepsilon_{\text{eff}} -> ε<sub>eff</sub>
    s = replaceBalancedUnary(s, "text|textrm|mathrm|mathbf|textbf|mathit|operatorname|boldsymbol|mathcal", (inner) => inner);

    // Accents & overlines
    s = replaceBalancedUnary(s, "overline|bar", (inner) => `<span class="rf-math-overline">${inner}</span>`);
    s = replaceBalancedUnary(s, "hat", (inner) => `${inner}\u0302`);
    s = replaceBalancedUnary(s, "vec", (inner) => `${inner}\u20D7`);

    // Spacing commands
    s = s.replace(/\\qquad/g, "&nbsp;&nbsp;&nbsp;&nbsp;");
    s = s.replace(/\\quad/g, "&nbsp;&nbsp;");
    s = s.replace(/\\[,;:\s]/g, " ");
    s = s.replace(/\\!/g, "");
    s = s.replace(/~/g, " ");

    // Fractions & square roots (fractions recursively render numerator/denominator)
    s = replaceBalancedFrac(s, isDisplay);
    s = replaceBalancedUnary(s, "sqrt", (inner) => {
      const rendered = renderLatexToHtml(inner, false);
      const plain = rendered.replace(/<[^>]+>/g, "");
      return /^[A-Za-z0-9α-ωΑ-Ω]$/.test(plain) ? `√${rendered}` : `√(${rendered})`;
    });

    // Degree shortcuts before general superscripts
    s = s.replace(/\^\s*\{\s*\\circ\s*\}/g, "°");
    s = s.replace(/\^\s*\\circ\b/g, "°");

    // Greek letters & RF symbols (longest command names first)
    const symbolMap = [
      ["varepsilon", "ε"],
      ["varepsilon", "ε"],
      ["varepsilon", "ε"],
      ["vartheta", "θ"],
      ["varphi", "φ"],
      ["Omega", "Ω"],
      ["omega", "ω"],
      ["varepsilon", "ε"],
      ["epsilon", "ε"],
      ["Lambda", "Λ"],
      ["lambda", "λ"],
      ["Gamma", "Γ"],
      ["gamma", "γ"],
      ["Delta", "Δ"],
      ["delta", "δ"],
      ["Theta", "Θ"],
      ["theta", "θ"],
      ["Sigma", "Σ"],
      ["sigma", "σ"],
      ["Upsilon", "Υ"],
      ["upsilon", "υ"],
      ["alpha", "α"],
      ["beta", "β"],
      ["kappa", "κ"],
      ["nabla", "∇"],
      ["partial", "∂"],
      ["infty", "∞"],
      ["angle", "∠"],
      ["perp", "⊥"],
      ["parallel", "∥"],
      ["propto", "∝"],
      ["approx", "≈"],
      ["equiv", "≡"],
      ["Leftrightarrow", "⇔"],
      ["leftrightarrow", "↔"],
      ["Rightarrow", "⇒"],
      ["Leftarrow", "⇐"],
      ["rightarrow", "→"],
      ["leftarrow", "←"],
      ["times", "×"],
      ["cdot", "·"],
      ["degree", "°"],
      ["circ", "°"],
      ["zeta", "ζ"],
      ["eta", "η"],
      ["Phi", "Φ"],
      ["phi", "φ"],
      ["Psi", "Ψ"],
      ["psi", "ψ"],
      ["chi", "χ"],
      ["rho", "ρ"],
      ["tau", "τ"],
      ["mu", "μ"],
      ["nu", "ν"],
      ["xi", "ξ"],
      ["Pi", "Π"],
      ["pi", "π"],
      ["ell", "ℓ"],
      ["leq", "≤"],
      ["geq", "≥"],
      ["neq", "≠"],
      ["le", "≤"],
      ["ge", "≥"],
      ["ne", "≠"],
      ["pm", "±"],
      ["mp", "∓"],
      ["div", "÷"],
      ["sim", "~"],
      ["to", "→"],
      ["in", "∈"],
      ["sum", "∑"],
      ["prod", "∏"],
      ["oint", "∮"],
      ["int", "∫"],
      ["deg", "°"],
      ["Re", "Re"],
      ["Im", "Im"],
    ];
    for (const [cmd, sym] of symbolMap) {
      s = s.replace(new RegExp(`\\\\${cmd}(?![A-Za-z])`, "g"), sym);
    }

    // Standard math functions
    s = s.replace(
      /\\(arcsin|arccos|arctan|sinh|cosh|tanh|sin|cos|tan|log|ln|exp|max|min|lim|det|arg)(?![A-Za-z])/g,
      "$1"
    );

    // Escaped punctuation
    s = s
      .replace(/\\%/g, "%")
      .replace(/\\_/g, "_")
      .replace(/\\\{/g, "{")
      .replace(/\\\}/g, "}")
      .replace(/\\\|/g, "‖")
      .replace(/\\\$/g, "$");

    // Subscripts & superscripts (braced first, then single-token)
    s = replaceBalancedScripts(s, "_", "sub");
    s = replaceBalancedScripts(s, "^", "sup");
    s = s.replace(/_([A-Za-z0-9α-ωΑ-Ω])/g, "<sub>$1</sub>");
    s = s.replace(/\^([A-Za-z0-9+\-*′°α-ωΑ-Ω])/g, "<sup>$1</sup>");

    // Line breaks in display math & strip leftover bare grouping braces
    if (isDisplay) {
      s = s.replace(/\\\\/g, "<br>");
    }
    s = s.replace(/[{}]/g, "");
    s = s.replace(/\s{2,}/g, " ").trim();
    return s;
  }

  function formatInlineMarkdown(escapedLine) {
    let out = escapedLine;
    const savedTokens = [];
    const stash = (html) => {
      const idx = savedTokens.length;
      savedTokens.push(html);
      return `\uE000RFTOK_${idx}\uE001`;
    };

    // Protect inline code spans first so $ inside `...` is never parsed as math
    out = out.replace(/`([^`]+)`/g, (_m, code) => stash(`<code>${code}</code>`));

    // Inline $$...$$ and $...$ math
    out = out.replace(/\$\$([^$\n]+)\$\$/g, (_m, tex) =>
      stash(`<span class="rf-math-inline">${renderLatexToHtml(tex, false)}</span>`)
    );
    out = out.replace(/\$([^\s$](?:[^$\n]*[^\s$])?)\$/g, (_m, tex) =>
      stash(`<span class="rf-math-inline">${renderLatexToHtml(tex, false)}</span>`)
    );

    out = out.replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>");
    out = out.replace(/(^|[^*])\*([^*\n]+)\*/g, "$1<em>$2</em>");
    out = out.replace(/\uE000RFTOK_(\d+)\uE001/g, (_m, idx) => savedTokens[Number(idx)] || "");
    return out;
  }

  function renderMarkdownToHtml(rawMd) {
    const text = (rawMd || "").replace(/\r\n/g, "\n").trim();
    if (!text) return "";

    const lines = text.split("\n");
    const htmlParts = [];
    let i = 0;

    while (i < lines.length) {
      const line = lines[i];
      const trimmed = line.trim();

      if (trimmed.startsWith("```")) {
        const codeBuf = [];
        i += 1;
        while (i < lines.length && !lines[i].trim().startsWith("```")) {
          codeBuf.push(lines[i]);
          i += 1;
        }
        i += 1;
        htmlParts.push(`<pre class="md-code-block">${escapeHtml(codeBuf.join("\n"))}</pre>`);
        continue;
      }

      if (trimmed.startsWith("$$")) {
        if (trimmed.endsWith("$$") && trimmed.length > 4) {
          const mathExpr = trimmed.slice(2, -2).trim();
          htmlParts.push(`<div class="rf-math-block md-math-block">${renderLatexToHtml(escapeHtml(mathExpr), true)}</div>`);
          i += 1;
          continue;
        }
        const mathBuf = [];
        const firstRest = trimmed.slice(2).trim();
        if (firstRest) mathBuf.push(firstRest);
        i += 1;
        while (i < lines.length && !lines[i].trim().endsWith("$$")) {
          mathBuf.push(lines[i]);
          i += 1;
        }
        if (i < lines.length) {
          const endRest = lines[i].trim().slice(0, -2).trim();
          if (endRest) mathBuf.push(endRest);
          i += 1;
        }
        htmlParts.push(`<div class="rf-math-block md-math-block">${renderLatexToHtml(escapeHtml(mathBuf.join("\n")), true)}</div>`);
        continue;
      }

      if (/^-{3,}$/.test(trimmed)) {
        htmlParts.push('<hr class="md-hr">');
        i += 1;
        continue;
      }

      const hMatch = trimmed.match(/^(#{1,4})\s+(.+)$/);
      if (hMatch) {
        const level = Math.min(4, Math.max(2, hMatch[1].length));
        htmlParts.push(`<h${level}>${formatInlineMarkdown(escapeHtml(hMatch[2]))}</h${level}>`);
        i += 1;
        continue;
      }

      if (trimmed.startsWith(">")) {
        const qLines = [];
        while (i < lines.length && lines[i].trim().startsWith(">")) {
          qLines.push(lines[i].trim().replace(/^>\s?/, ""));
          i += 1;
        }
        htmlParts.push(
          `<blockquote class="md-blockquote">${formatInlineMarkdown(escapeHtml(qLines.join(" ")))}</blockquote>`
        );
        continue;
      }

      if (trimmed.startsWith("|") && i + 1 < lines.length && /^\|\s*:?-+:?/.test(lines[i + 1].trim())) {
        const parseRow = (r) =>
          r
            .trim()
            .replace(/^\|/, "")
            .replace(/\|$/, "")
            .split("|")
            .map((c) => formatInlineMarkdown(escapeHtml(c.trim())));
        const headers = parseRow(trimmed);
        i += 2;
        const bodyRows = [];
        while (i < lines.length && lines[i].trim().startsWith("|")) {
          bodyRows.push(parseRow(lines[i]));
          i += 1;
        }
        const ths = headers.map((h) => `<th>${h}</th>`).join("");
        const trs = bodyRows
          .map((row) => `<tr>${row.map((c) => `<td>${c}</td>`).join("")}</tr>`)
          .join("");
        htmlParts.push(
          `<div class="table-wrap"><table class="data-table"><thead><tr>${ths}</tr></thead><tbody>${trs}</tbody></table></div>`
        );
        continue;
      }

      if (/^[-*]\s+/.test(trimmed)) {
        const items = [];
        while (i < lines.length && /^[-*]\s+/.test(lines[i].trim())) {
          items.push(formatInlineMarkdown(escapeHtml(lines[i].trim().replace(/^[-*]\s+/, ""))));
          i += 1;
        }
        htmlParts.push(`<ul class="bullet-list">${items.map((it) => `<li>${it}</li>`).join("")}</ul>`);
        continue;
      }

      if (/^\d+\.\s+/.test(trimmed)) {
        const items = [];
        while (i < lines.length && /^\d+\.\s+/.test(lines[i].trim())) {
          items.push(formatInlineMarkdown(escapeHtml(lines[i].trim().replace(/^\d+\.\s+/, ""))));
          i += 1;
        }
        htmlParts.push(`<ol class="bullet-list">${items.map((it) => `<li>${it}</li>`).join("")}</ol>`);
        continue;
      }

      if (!trimmed) {
        i += 1;
        continue;
      }

      const pLines = [];
      while (
        i < lines.length &&
        lines[i].trim() &&
        !lines[i].trim().startsWith("#") &&
        !lines[i].trim().startsWith("```") &&
        !lines[i].trim().startsWith("$$") &&
        !lines[i].trim().startsWith(">") &&
        !lines[i].trim().startsWith("|") &&
        !/^[-*]\s+/.test(lines[i].trim()) &&
        !/^\d+\.\s+/.test(lines[i].trim()) &&
        !/^-{3,}$/.test(lines[i].trim())
      ) {
        pLines.push(lines[i].trim());
        i += 1;
      }
      htmlParts.push(`<p>${formatInlineMarkdown(escapeHtml(pLines.join(" ")))}</p>`);
    }

    return htmlParts.join("\n");
  }

  function renderCitationsHtml(citations) {
    if (!Array.isArray(citations) || citations.length === 0) return "";
    const valid = citations.filter((c) => c && isSafeWebUrl(c.url));
    if (valid.length === 0) return "";
    return valid
      .map(
        (c, idx) =>
          `<a class="citation-pill" href="${escapeHtml(c.url)}" target="_blank" rel="noopener noreferrer" title="${escapeHtml(c.title || c.url)}">` +
          `<span>[${idx + 1}] ${escapeHtml(c.title || c.url)}</span></a>`
      )
      .join("");
  }

  // ---------------------------------------------------------------------------
  // Status, Tiers, Quota & Plans Modal
  // ---------------------------------------------------------------------------
  function updateTierPillsUi() {
    if (el.devTierSelect) {
      el.devTierSelect.value = state.activeTier === "free" ? "free" : "pro";
    }
    const isPro = state.activeTier === "pro";
    const access = state.proAccess;
    const isProv = Boolean(access && (access.is_provisional || access.provisional));
    const daysLeft = access && typeof access.days_remaining === "number" ? access.days_remaining : null;

    if (isPro) {
      if (isProv) {
        el.headerTierText.textContent = "Pro (24h Provisional)";
        el.sidebarTierPill.textContent = "Pro (24h)";
        if (el.headerPlansBtn) {
          el.headerPlansBtn.classList.add("pro-provisional");
          el.headerPlansBtn.classList.remove("pro-active");
        }
      } else if (daysLeft !== null && daysLeft > 0) {
        el.headerTierText.textContent = `Pro · ${daysLeft} days left`;
        el.sidebarTierPill.textContent = `Pro · ${daysLeft}d`;
        if (el.headerPlansBtn) {
          el.headerPlansBtn.classList.add("pro-active");
          el.headerPlansBtn.classList.remove("pro-provisional");
        }
      } else {
        el.headerTierText.textContent = "Pro";
        el.sidebarTierPill.textContent = "Pro";
        if (el.headerPlansBtn) {
          el.headerPlansBtn.classList.add("pro-active");
          el.headerPlansBtn.classList.remove("pro-provisional");
        }
      }
    } else {
      const lbl = TIER_LABELS[state.activeTier] || "Free";
      el.headerTierText.textContent = lbl;
      el.sidebarTierPill.textContent = lbl;
      if (el.headerPlansBtn) {
        el.headerPlansBtn.classList.remove("pro-active", "pro-provisional");
      }
    }
  }

  function showProExpiryBanner(message) {
    const cleanMsg =
      String(message || "").trim() ||
      "Your 90-day Pro plan has expired — Renew to continue using all 32+ RF Super Models.";
    if (el.proExpiryText) {
      el.proExpiryText.textContent = cleanMsg;
    }
    if (el.proExpiryBanner) {
      el.proExpiryBanner.classList.remove("hidden");
    }
    if (!state.expiryToastShown) {
      state.expiryToastShown = true;
      showToast(cleanMsg, "info");
    }
  }

  function hideProExpiryBanner() {
    if (el.proExpiryBanner) {
      el.proExpiryBanner.classList.add("hidden");
    }
  }

  function applyBillingStatusPayload(billing) {
    if (!billing || typeof billing !== "object") return;
    state.billingStatus = billing;
    const st = String(billing.status || "free").toLowerCase();

    if (st === "active" || st === "provisional") {
      const isProv = st === "provisional" || Boolean(billing.is_provisional);
      state.activeTier = "pro";
      state.proAccess = billing.pro_access || {
        code: billing.code || state.proCode,
        email: billing.email || state.proEmail,
        expires_at: billing.expires_at,
        days_remaining: billing.days_remaining,
        hours_remaining: billing.hours_remaining,
        provisional: isProv,
        is_provisional: isProv,
      };
      state.proAccess.is_provisional = isProv;
      state.proAccess.provisional = isProv;

      const resolvedCode = String(billing.code || state.proAccess.code || state.proCode || "").trim().toUpperCase();
      const resolvedEmail = String(billing.email || state.proAccess.email || state.proEmail || "").trim().toLowerCase();
      if (resolvedCode || resolvedEmail) {
        saveProCode(resolvedCode, resolvedEmail, { provisional: isProv });
      }
      hideProExpiryBanner();
      updateTierPillsUi();
      updateAuthProfileUi();
      renderRedeemStripNote();
      return;
    }

    if (st === "expired") {
      saveProCode("", state.proEmail || "", { clearEmail: false });
      state.activeTier = billing.active_tier || "free";
      state.proAccess = null;
      updateTierPillsUi();
      renderRedeemStripNote();
      const expMsg =
        billing.expired_message ||
        (billing.expired_on
          ? `Your 90-day Pro plan expired on ${billing.expired_on} — Renew`
          : "Your 90-day Pro plan has expired — Renew");
      showProExpiryBanner(expMsg);
      return;
    }

    if (st === "revoked") {
      saveProCode("", state.proEmail || "", { clearEmail: false });
      state.activeTier = billing.active_tier || "free";
      state.proAccess = null;
      hideProExpiryBanner();
      updateTierPillsUi();
      updateAuthProfileUi();
      renderRedeemStripNote();
      return;
    }

    if (billing.active_tier) {
      state.activeTier = billing.active_tier;
    }
    state.proAccess = billing.pro_access || null;
    hideProExpiryBanner();
    updateTierPillsUi();
    renderRedeemStripNote();
  }

  function applyStatusPayload(status) {
    if (!status) return;
    state.geminiStatus = Object.assign({}, state.geminiStatus, status);

    if (status.available_models && typeof status.available_models === "object") {
      if (Array.isArray(status.available_models.gemini) && status.available_models.gemini.length) {
        state.availableModels.gemini = status.available_models.gemini.slice();
      }
      if (Array.isArray(status.available_models.openai) && status.available_models.openai.length) {
        state.availableModels.openai = status.available_models.openai.slice();
      }
      syncModelSelectorUi();
    }

    if (typeof status.dev_mode === "boolean") {
      state.devMode = status.dev_mode;
      el.devTierSwitcher.classList.toggle("hidden", !state.devMode);
    }
    if (status.pro_access !== undefined) {
      state.proAccess = status.pro_access;
    }
    if (status.active_tier) {
      state.activeTier = status.active_tier;
    }
    updateTierPillsUi();
    if (status.owner_upi_id) {
      state.ownerUpiId = status.owner_upi_id;
      state.upiConfigured = Boolean(status.upi_configured);
    }
    if (status.tiers) {
      state.tiers = status.tiers;
    }
    if (status.quota) {
      state.quota = status.quota;
      if (!status.quota.bypassed && typeof status.quota.remaining === "number") {
        el.quotaBadge.textContent = `${status.quota.remaining}/${status.quota.limit} left today`;
        el.quotaBadge.classList.remove("hidden");
      } else if (status.quota.reason === "byok") {
        el.quotaBadge.textContent = "BYOK Unlimited";
        el.quotaBadge.classList.remove("hidden");
      } else {
        el.quotaBadge.classList.add("hidden");
      }
    }

    if ("active_provider" in status || "configured" in status) {
      const activeProv = status.active_provider || (status.configured ? "gemini" : "offline");
      el.modeBadge.classList.remove("live-gemini", "live-openai", "live-gold");
      if (status.configured || activeProv !== "offline") {
        const displayModel = status.model || state.aiModel || "AI";
        if (activeProv === "openai") {
          el.modeBadge.textContent = `ChatGPT · ${displayModel}`;
          el.modeBadge.classList.add("live-openai");
        } else if (activeProv === "gemini") {
          el.modeBadge.textContent = `Gemini · ${displayModel}`;
          el.modeBadge.classList.add("live-gemini");
        } else {
          const provName = activeProv.charAt(0).toUpperCase() + activeProv.slice(1);
          el.modeBadge.textContent = `${provName} · ${displayModel}`;
          el.modeBadge.classList.add("live-gold");
        }
        el.apiFallbackBanner.classList.add("hidden");
      } else {
        el.modeBadge.textContent = "Offline RF";
        if (!state.noticeDismissed) {
          el.apiFallbackBanner.classList.remove("hidden");
        }
      }
    }
  }

  function isInstitutionalEmail(email) {
    const lower = (email || "").trim().toLowerCase();
    const parts = lower.split("@");
    if (parts.length !== 2 || !parts[1].includes(".")) return false;
    const domain = parts[1];
    const suffixes = [".edu", ".ac.in", ".edu.in", ".ernet.in", ".res.in", ".ac.uk", ".edu.au", ".edu.sg"];
    if (suffixes.some((s) => domain.endsWith(s))) return true;
    const personal = ["gmail.com", "yahoo.com", "outlook.com", "hotmail.com", "icloud.com", "protonmail.com"];
    return !personal.includes(domain) && (domain.includes("college") || domain.includes("univ") || domain.includes("iit") || domain.includes("nit"));
  }

  function hideCollegeAutocomplete() {
    if (el.collegeAutocompleteList) {
      el.collegeAutocompleteList.classList.add("hidden");
      el.collegeAutocompleteList.innerHTML = "";
    }
  }

  function renderCollegeAutocomplete(colleges) {
    if (!el.collegeAutocompleteList) return;
    if (!Array.isArray(colleges) || colleges.length === 0) {
      hideCollegeAutocomplete();
      return;
    }
    el.collegeAutocompleteList.innerHTML = "";
    colleges.forEach((col) => {
      const name = String(col.name || "").trim();
      if (!name) return;
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = "college-option-btn";
      btn.setAttribute("role", "option");
      const locParts = [col.short_name, col.state, col.category].filter(Boolean).join(" · ");
      const domains = Array.isArray(col.domains) ? col.domains.slice(0, 2).join(", ") : (col.domain || "");
      btn.innerHTML = `
        <span class="college-option-name">${escapeHtml(name)}</span>
        <span class="college-option-meta">
          ${locParts ? `<span>${escapeHtml(locParts)}</span>` : ""}
          ${domains ? `<span class="college-option-domain">${escapeHtml(domains)}</span>` : ""}
        </span>
      `;
      btn.addEventListener("mousedown", (evt) => {
        evt.preventDefault();
        if (el.upiCollegeInput) el.upiCollegeInput.value = name;
        state.selectedCollegeName = name;
        hideCollegeAutocomplete();
        scheduleVerifyStudentEmail();
      });
      el.collegeAutocompleteList.appendChild(btn);
    });
    el.collegeAutocompleteList.classList.remove("hidden");
  }

  function scheduleCollegeSearch() {
    if (state.collegeSearchTimer) {
      window.clearTimeout(state.collegeSearchTimer);
      state.collegeSearchTimer = null;
    }
    const q = el.upiCollegeInput ? el.upiCollegeInput.value.trim() : "";
    state.selectedCollegeName = q;
    if (q.length < 2) {
      hideCollegeAutocomplete();
      return;
    }
    state.collegeSearchTimer = window.setTimeout(async () => {
      state.collegeSearchTimer = null;
      try {
        const resp = await apiFetch(`/api/colleges/search?q=${encodeURIComponent(q)}`);
        if (!resp.ok) {
          hideCollegeAutocomplete();
          return;
        }
        const data = await resp.json();
        renderCollegeAutocomplete(data.colleges || []);
      } catch (_err) {
        hideCollegeAutocomplete();
      }
    }, 180);
  }

  function renderEmailVerificationHint(res) {
    if (!el.upiEmailHint) return;
    if (!res || typeof res !== "object") {
      updateEmailHintFallback();
      return;
    }
    const isVerified = Boolean(
      res.verified_domain || res.is_verified_college_domain || res.is_college_email || res.verified
    );
    const matchedName = String(res.matched_college || res.college_name || "").trim();
    const badgeLabel = String(res.badge || (isVerified ? "Verified College Domain" : "Manual ID Review")).trim();
    const note = String(res.message || res.note || "").trim();

    if (isVerified) {
      el.upiEmailHint.className = "email-hint good";
      el.upiEmailHint.innerHTML =
        `<span class="email-verify-badge verified">${escapeHtml(badgeLabel)}</span>` +
        `<span>${escapeHtml(matchedName && !note.includes(matchedName) ? `${matchedName} — ${note || "official college domain recognized."}` : (note || "Official college email domain recognized."))}</span>`;
    } else {
      el.upiEmailHint.className = "email-hint warn";
      el.upiEmailHint.innerHTML =
        `<span class="email-verify-badge manual">${escapeHtml(badgeLabel)}</span>` +
        `<span>${escapeHtml(note || "Personal/Gmail address — please upload your College ID Card or Fee Receipt below for ₹49 verification.")}</span>`;
    }
  }

  function updateEmailHintFallback() {
    if (state.proPlanOption !== "student") {
      el.upiEmailHint.classList.add("hidden");
      return;
    }
    const val = el.upiEmailInput.value.trim();
    if (!val || !val.includes("@")) {
      el.upiEmailHint.textContent = "Use your institutional college email (.edu, .ac.in, .edu.in) or Gmail + College ID/fee receipt.";
      el.upiEmailHint.className = "email-hint";
      return;
    }
    if (isInstitutionalEmail(val)) {
      el.upiEmailHint.className = "email-hint good";
      el.upiEmailHint.innerHTML =
        '<span class="email-verify-badge verified">Verified College Domain</span>' +
        "<span>College / institutional email domain recognized.</span>";
    } else {
      el.upiEmailHint.className = "email-hint warn";
      el.upiEmailHint.innerHTML =
        '<span class="email-verify-badge manual">Manual ID Review</span>' +
        "<span>Personal/Gmail domain — admin will verify using your uploaded College ID / Fee Receipt.</span>";
    }
  }

  function scheduleVerifyStudentEmail() {
    if (state.emailVerifyTimer) {
      window.clearTimeout(state.emailVerifyTimer);
      state.emailVerifyTimer = null;
    }
    if (state.proPlanOption !== "student") {
      el.upiEmailHint.classList.add("hidden");
      return;
    }
    const emailVal = el.upiEmailInput ? el.upiEmailInput.value.trim() : "";
    if (!emailVal || !emailVal.includes("@") || !emailVal.split("@")[1].includes(".")) {
      updateEmailHintFallback();
      return;
    }
    const collegeVal = el.upiCollegeInput ? el.upiCollegeInput.value.trim() : "";
    state.emailVerifyTimer = window.setTimeout(async () => {
      state.emailVerifyTimer = null;
      try {
        const resp = await apiFetch("/api/colleges/verify-email", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ email: emailVal, college_name: collegeVal }),
        });
        if (!resp.ok) {
          updateEmailHintFallback();
          return;
        }
        const data = await resp.json();
        renderEmailVerificationHint(data);
      } catch (_err) {
        updateEmailHintFallback();
      }
    }, 220);
  }

  function updateEmailHint() {
    if (state.proPlanOption !== "student") {
      el.upiEmailHint.classList.add("hidden");
      return;
    }
    scheduleVerifyStudentEmail();
  }

  async function openUpiPaymentFlow(planOption) {
    state.proPlanOption = planOption === "student" ? "student" : "standard";
    const isStudent = state.proPlanOption === "student";

    el.plansGrid.classList.add("hidden");
    el.upiPaymentSection.classList.remove("hidden");
    el.checkoutStatusBox.classList.add("hidden");

    el.upiPanelTitle.textContent = isStudent
      ? "College Student Pro — Direct UPI (₹49 / 3 months)"
      : "Pro Plan — Direct UPI (₹299 / 3 months)";
    el.upiPanelSub.textContent = isStudent
      ? "Scan QR to pay ₹49, select your Indian college, enter your email + 12-digit UTR, and upload College ID or Fee Receipt."
      : "Scan QR to pay ₹299, then enter your email and 12-digit UPI UTR below for approval.";
    el.upiAmountBadge.textContent = isStudent ? "₹49 / 3 months (Student)" : "₹299 / 3 months";
    el.upiEmailLabel.textContent = isStudent
      ? "College Email Address (.ac.in / .edu.in / .edu) or Gmail"
      : "Email Address (for receiving your 90-day Pro code)";
    el.upiEmailInput.placeholder = isStudent
      ? "you@college.ac.in (or Gmail + College ID/fee receipt)"
      : "you@example.com (Gmail, work, or college email)";
    if (state.authUser && state.authUser.email && !el.upiEmailInput.value.trim()) {
      el.upiEmailInput.value = state.authUser.email;
    }
    if (el.studentCollegeGroup) {
      el.studentCollegeGroup.classList.toggle("hidden", !isStudent);
    }
    hideCollegeAutocomplete();
    el.studentProofGroup.classList.toggle("hidden", !isStudent);
    el.upiProofInput.required = isStudent;
    updateEmailHint();

    try {
      const resp = await apiFetch(`/api/billing/upi-info?plan=${encodeURIComponent(state.proPlanOption)}`);
      const info = await resp.json();
      if (!resp.ok) throw new Error(info.detail || "Unable to load UPI details");
      state.ownerUpiId = info.owner_upi_id;
      state.upiConfigured = Boolean(info.upi_configured);
      el.upiIdCode.textContent = info.owner_upi_id;
      el.upiDeepLinkBtn.href = info.upi_uri;
      const qrSep = String(info.qr_url || "").includes("?") ? "&" : "?";
      el.upiQrImage.src = `${info.qr_url}${qrSep}t=${Date.now()}`;
    } catch (err) {
      showToast(err.message || "Could not load UPI QR code.", "error");
    }
  }

  function renderRedeemStripNote() {
    if (state.proAccess && state.proAccess.code) {
      const exp = (state.proAccess.expires_at || "").slice(0, 10);
      el.redeemActiveNote.innerHTML = `Active code <code>${escapeHtml(state.proAccess.code)}</code> &mdash; valid until ${escapeHtml(exp)} (${escapeHtml(state.proAccess.days_remaining)} days left).`;
    } else {
      el.redeemActiveNote.innerHTML = "Enter your 90-day <code>RFPRO-XXXX-XXXX</code> code to unlock Pro in this browser.";
    }
  }

  function renderPlansModal() {
    const catalog = state.tiers || {};
    const freeTier = catalog.free || {
      id: "free",
      name: "Free",
      price_inr: 0,
      billing_period: "forever",
      highlights: [
        "Chat (Gemini + ChatGPT) & limited daily Deep Research queries",
        "60 fps interactive HTML5 Canvas animations (always free!)",
        "Upload any file, image, PDF, doc, code, or .s1p/.s2p/.s4p (live Smith Chart)",
        "Export PDF, DOCX, Markdown & Anki CSV study documents",
        "Built-in RF & Telecom presets + BYOK (Gemini / OpenAI / Groq / OpenRouter)",
      ],
    };
    const proTier = catalog.pro || {
      id: "pro",
      name: "Pro Plan",
      price_inr: 299,
      student_price_inr: 49,
      billing_period: "3 months",
      highlights: [
        "All 32 RF Super Models (Optimization, Surrogate Modeling, PyAEDT Automation)",
        "Unlimited Deep Research with grounded web citations",
        "60 fps Video Export & downloadable PyAEDT / Python automation scripts",
        "Supabase cloud sync for Projects, Custom Skills & Study History",
      ],
    };

    const isFreeActive = state.activeTier === "free";
    const isProActive = state.activeTier === "pro";

    if (el.restoreProBox) el.restoreProBox.classList.toggle("hidden", isProActive);
    if (el.redeemProStrip) el.redeemProStrip.classList.toggle("hidden", isProActive);

    el.upiPaymentSection.classList.add("hidden");
    el.plansGrid.classList.remove("hidden");
    el.plansGrid.innerHTML = "";
    renderRedeemStripNote();

    // Card 1: Free (₹0 / forever)
    const freeCard = document.createElement("div");
    freeCard.className = `plan-card ${isFreeActive ? "active-plan" : ""}`;
    const freeList = (freeTier.highlights || []).map((h) => `<li>${escapeHtml(h)}</li>`).join("");
    const freeBtnHtml = isFreeActive
      ? `<button type="button" class="export-btn ready" disabled>Current Active Plan</button>`
      : "";
    freeCard.innerHTML = `
      <div>
        <div class="plan-name-row">
          <span class="plan-name">${escapeHtml(freeTier.name)}</span>
          ${isFreeActive ? '<span class="tier-mini-pill">Active</span>' : ""}
        </div>
        <div class="plan-price">₹0 <span class="plan-period">/ forever</span></div>
        <ul class="plan-list">${freeList}</ul>
      </div>
      ${freeBtnHtml ? `<div>${freeBtnHtml}</div>` : ""}
    `;
    el.plansGrid.appendChild(freeCard);

    // Card 2: Pro Plan (₹299 Standard / ₹49 Verified Student toggle)
    const isStudent = state.proPlanOption === "student";
    const activePrice = isStudent ? (proTier.student_price_inr || 49) : (proTier.price_inr || 299);
    const proCard = document.createElement("div");
    proCard.className = `plan-card ${isProActive ? "active-plan" : ""}`;
    const proList = (proTier.highlights || []).map((h) => `<li>${escapeHtml(h)}</li>`).join("");

    let proActionHtml = `<button type="button" class="canvas-chip primary-chip" id="payViaUpiBtn">Pay ₹${escapeHtml(activePrice)} via UPI</button>`;
    if (isProActive) {
      const pa = state.proAccess || {};
      const isProv = Boolean(pa.provisional || pa.is_provisional);
      const daysLeft = pa.days_remaining;
      const proActiveLabel = isProv
        ? "Current Active Plan (24h Provisional)"
        : daysLeft !== undefined && daysLeft !== null
        ? `Current Active Plan (${daysLeft} days left)`
        : "Current Active Plan";
      proActionHtml = `<button type="button" class="export-btn ready pro-active-badge-btn" disabled>${escapeHtml(proActiveLabel)}</button>`;
    }

    proCard.innerHTML = `
      <div>
        <div class="plan-name-row">
          <span class="plan-name">${escapeHtml(proTier.name)}</span>
          ${isProActive ? '<span class="tier-mini-pill">Active</span>' : '<span class="tier-mini-pill">90 Days</span>'}
        </div>

        ${
          isProActive
            ? ""
            : `<div class="pro-toggle" role="tablist" aria-label="Choose Standard or Student pricing">
                <button type="button" class="pro-toggle-btn ${!isStudent ? "active" : ""}" data-pro-opt="standard" role="tab" aria-selected="${!isStudent ? "true" : "false"}">
                  Standard User<br>₹${escapeHtml(proTier.price_inr || 299)} / 3 mo
                </button>
                <button type="button" class="pro-toggle-btn ${isStudent ? "active" : ""}" data-pro-opt="student" role="tab" aria-selected="${isStudent ? "true" : "false"}">
                  College Student<br>₹${escapeHtml(proTier.student_price_inr || 49)} / 3 mo
                </button>
              </div>`
        }

        <div class="plan-price">₹${escapeHtml(activePrice)} <span class="plan-period">/ 3 months</span></div>
        ${
          !isProActive && isStudent
            ? '<div class="student-req-note">Requires College Email + College ID Card or Fee Receipt</div>'
            : ""
        }
        <ul class="plan-list">${proList}</ul>
      </div>
      <div>
        ${proActionHtml}
      </div>
    `;
    el.plansGrid.appendChild(proCard);

    proCard.querySelectorAll("[data-pro-opt]").forEach((btn) => {
      btn.addEventListener("click", () => {
        state.proPlanOption = btn.getAttribute("data-pro-opt") || "standard";
        renderPlansModal();
      });
    });

    const payBtn = proCard.querySelector("#payViaUpiBtn");
    if (payBtn) {
      payBtn.addEventListener("click", () => {
        if (!state.authUser) {
          openAuthModal("register", {
            afterAuthPlan: state.proPlanOption,
            subtitle: "Create a free account or sign in so your Pro plan stays permanently linked to your email across devices.",
          });
          return;
        }
        openUpiPaymentFlow(state.proPlanOption);
      });
    }

    const freeBtn = freeCard.querySelector("[data-switch-tier='free']");
    if (freeBtn) {
      freeBtn.addEventListener("click", () => {
        if (state.devMode) {
          switchDevTier("free");
        } else {
          closePlansModal();
        }
      });
    }
  }

  function openPlansModal(noticeMsg) {
    el.checkoutStatusBox.classList.add("hidden");
    el.checkoutStatusBox.textContent = "";
    renderPlansModal();
    if (noticeMsg) {
      el.checkoutStatusBox.textContent = noticeMsg;
      el.checkoutStatusBox.classList.remove("hidden");
    }
    el.plansModal.classList.remove("hidden");
  }

  function closePlansModal() {
    el.plansModal.classList.add("hidden");
    el.upiPaymentSection.classList.add("hidden");
    el.plansGrid.classList.remove("hidden");
  }

  async function switchDevTier(tierId) {
    try {
      const resp = await apiFetch("/api/dev/tier", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ tier: tierId }),
      });
      const data = await resp.json();
      if (!resp.ok) throw new Error(data.detail || "Failed to switch dev tier");
      state.activeTier = data.active_tier;
      await fetchStatus();
      fetchSuperModels();
      fetchSkills();
      if (!el.plansModal.classList.contains("hidden")) renderPlansModal();
      showToast(`Dev tier switched to ${TIER_LABELS[state.activeTier] || state.activeTier}`, "success");
    } catch (err) {
      showToast(err.message || "Could not switch tier.", "error");
    }
  }

  // ---------------------------------------------------------------------------
  // Theme Handling + Iframe, Equation, Smith & Design System Sync
  // ---------------------------------------------------------------------------
  function syncIframeTheme() {
    try {
      const srcAttr = el.motionFrame && el.motionFrame.getAttribute("src");
      if (!srcAttr || srcAttr === "about:blank") return;
      const doc = el.motionFrame.contentDocument;
      if (!doc || !doc.documentElement) return;
      doc.documentElement.setAttribute("data-theme", state.theme);
      const innerBtn = doc.getElementById("themeToggle");
      if (innerBtn) {
        innerBtn.textContent = state.theme === "dark" ? "Theme: Dark" : "Theme: Light";
      }
    } catch (_err) {
      // Frame not yet loaded
    } finally {
      if (el.motionFrame) el.motionFrame.classList.remove("frame-loading");
    }
  }

  function refreshEquationImages() {
    document.querySelectorAll("img[data-eq-base]").forEach((img) => {
      const base = img.getAttribute("data-eq-base");
      if (base) {
        img.src = `${base}?theme=${encodeURIComponent(state.theme)}`;
      }
    });
  }

  function applyTheme(theme) {
    state.theme = theme === "light" ? "light" : "dark";
    document.documentElement.setAttribute("data-theme", state.theme);
    try {
      window.localStorage.setItem(THEME_STORAGE_KEY, state.theme);
    } catch (_err) {
      // Ignore
    }
    if (state.theme === "dark") {
      el.themeIcon.innerHTML = sunSvg();
      el.themeLabel.textContent = "Light mode";
    } else {
      el.themeIcon.innerHTML = moonSvg();
      el.themeLabel.textContent = "Dark mode";
    }
    syncIframeTheme();
    refreshEquationImages();
    if (state.rfAnalysis) {
      drawSmithAndSweep();
    }
    if (state.activeWorkspace === "design") {
      scheduleDesignSystemRender();
    }
  }

  function initTheme() {
    let saved = null;
    try {
      saved = window.localStorage.getItem(THEME_STORAGE_KEY);
    } catch (_err) {
      saved = null;
    }
    applyTheme(saved === "light" ? "light" : "dark");
  }

  // ---------------------------------------------------------------------------
  // Workspace Navigation (Chat / Projects / Skills / Plugins / Design System)
  // ---------------------------------------------------------------------------
  function switchWorkspace(wsName) {
    const valid = ["chat", "projects", "skills", "plugins", "design"];
    const target = valid.includes(wsName) ? wsName : "chat";
    state.activeWorkspace = target;

    if (el.sidebarNav) {
      el.sidebarNav.querySelectorAll(".nav-item").forEach((btn) => {
        const isActive = btn.getAttribute("data-workspace") === target;
        btn.classList.toggle("active", isActive);
        if (isActive) btn.setAttribute("aria-current", "page");
        else btn.removeAttribute("aria-current");
      });
    }

    const isChat = target === "chat";
    if (el.chatPane) el.chatPane.classList.toggle("workspace-mode", !isChat);
    if (el.promptDock) el.promptDock.classList.toggle("hidden", !isChat);

    if (target !== "design" && state.designSystemRaf) {
      window.cancelAnimationFrame(state.designSystemRaf);
      state.designSystemRaf = null;
    }

    el.wsProjects.classList.toggle("hidden", target !== "projects");
    el.wsSkills.classList.toggle("hidden", target !== "skills");
    el.wsPlugins.classList.toggle("hidden", target !== "plugins");
    el.wsDesign.classList.toggle("hidden", target !== "design");

    if (isChat) {
      const hasThread = Boolean(state.activeDetail || !el.assistantTurn.classList.contains("hidden"));
      el.welcomeScreen.classList.toggle("hidden", hasThread);
      el.chatThread.classList.toggle("hidden", !hasThread);
      if (el.chatScroll) {
        el.chatScroll.style.paddingBottom = el.promptDock ? `${el.promptDock.offsetHeight + 24}px` : "";
      }
    } else {
      el.welcomeScreen.classList.add("hidden");
      el.chatThread.classList.add("hidden");
      if (el.chatScroll) el.chatScroll.style.paddingBottom = "";
      if (state.canvasOpen) {
        setCanvasOpen(false);
      } else {
        cancelAllAnimationLoops();
        pauseMotionFrame();
      }
    }

    closeMobileSidebar();
    el.chatScroll.scrollTop = 0;

    if (target === "projects") {
      fetchProjects();
    } else if (target === "skills") {
      fetchSuperModels();
      fetchSkills();
    } else if (target === "plugins") {
      fetchPlugins();
      if (state.projects.length === 0) fetchProjects();
    } else if (target === "design") {
      scheduleDesignSystemRender();
    }
  }

  // ---------------------------------------------------------------------------
  // Sidebar, Resizable Canvas & Mobile Screen Banner
  // ---------------------------------------------------------------------------
  function isNarrowScreen() {
    return window.innerWidth <= 860;
  }

  function updateMobileDesktopBanner() {
    const narrow = window.innerWidth < 1024;
    el.mobileDesktopBanner.classList.toggle("hidden", !narrow || state.mobileBannerDismissed);
  }

  function setSidebarCollapsed(collapsed) {
    state.sidebarCollapsed = Boolean(collapsed);
    el.sidebar.classList.toggle("collapsed", state.sidebarCollapsed);
    el.sidebarToggleBtn.setAttribute("aria-expanded", state.sidebarCollapsed ? "false" : "true");
    try {
      window.localStorage.setItem(SIDEBAR_STORAGE_KEY, state.sidebarCollapsed ? "1" : "0");
    } catch (_err) {
      // Ignore
    }
  }

  function openMobileSidebar() {
    el.sidebar.classList.add("mobile-open");
    el.sidebarBackdrop.classList.remove("hidden");
  }

  function closeMobileSidebar() {
    el.sidebar.classList.remove("mobile-open");
    el.sidebarBackdrop.classList.add("hidden");
  }

  function applyCanvasWidthPct(pct) {
    const clamped = Math.max(50, Math.min(65, Number(pct) || 54));
    state.canvasWidthPct = clamped;
    document.documentElement.style.setProperty("--canvas-w", `${clamped.toFixed(1)}%`);
    try {
      window.localStorage.setItem(CANVAS_WIDTH_STORAGE_KEY, String(clamped));
    } catch (_err) {
      // Ignore
    }
  }

  function updateCanvasChipLabels() {
    const hasContent = Boolean(state.activeDetail || state.rfAnalysis || state.skillRun);
    const label = state.canvasOpen ? "Hide Studio Canvas" : "Open Studio Canvas";
    el.openCanvasChipText.textContent = label;
    el.headerCanvasBtnText.textContent = label;
    el.headerCanvasBtn.classList.toggle("hidden", !hasContent);
  }

  function switchCanvasTab(tabName) {
    state.canvasTab = tabName;
    document.querySelectorAll(".canvas-tab").forEach((btn) => {
      const active = btn.getAttribute("data-canvas-tab") === tabName;
      btn.classList.toggle("active", active);
      btn.setAttribute("aria-selected", active ? "true" : "false");
    });

    el.canvasViewMotion.classList.toggle("hidden", tabName !== "motion");
    el.canvasViewSmith.classList.toggle("hidden", tabName !== "smith");
    el.canvasViewSkill.classList.toggle("hidden", tabName !== "skill");
    el.canvasExportRow.classList.toggle("hidden", tabName !== "motion" || !state.activeDetail);

    if (tabName !== "smith") {
      if (state.lmatchAnimRaf) {
        window.cancelAnimationFrame(state.lmatchAnimRaf);
        state.lmatchAnimRaf = null;
      }
      if (state.rfHoverRaf) {
        window.cancelAnimationFrame(state.rfHoverRaf);
        state.rfHoverRaf = null;
      }
    }

    if (tabName === "motion") {
      const sb = state.activeDetail && state.activeDetail.concept && state.activeDetail.concept.motion_storyboard;
      el.canvasTitle.textContent = (sb && sb.title) || (state.activeDetail && state.activeDetail.concept.topic_title) || "Motion Lab";
      el.canvasSubtitle.textContent = (sb && sb.subtitle) || "Interactive 60 fps HTML5 Canvas RF physics lab";
      el.motionEmptyState.classList.toggle("hidden", Boolean(state.activeDetail));
      el.motionFrame.classList.toggle("hidden", !state.activeDetail);
      if (state.canvasOpen && state.activeDetail) {
        resumeMotionFrame();
      }
    } else if (tabName === "smith") {
      pauseMotionFrame();
      el.canvasTitle.textContent = "Smith Chart & S-Parameter Analyzer";
      el.canvasSubtitle.textContent = state.rfAnalysis
        ? `${state.rfAnalysis.filename} · ${state.rfAnalysis.n_ports}-Port · Z0 = ${state.rfAnalysis.z0_ohm} Ω`
        : "Touchstone .s1p / .s2p / .s4p L-Match & MIMO ECC/DG";
      window.setTimeout(() => {
        if (state.rfAnalysis && state.canvasTab === "smith" && state.canvasOpen) {
          drawSmithAndSweep();
          if (el.showLMatchToggle.checked && !state.lmatchAnimRaf) {
            startLMatchAnimation();
          }
        }
      }, 20);
    } else if (tabName === "skill") {
      pauseMotionFrame();
      el.canvasTitle.textContent = "Pro Skill / PyAEDT Automation";
      el.canvasSubtitle.textContent = state.skillRun
        ? state.skillRun.title || "Generated HFSS / RF Skill Artifact"
        : "Ansys HFSS PyAEDT & Deep RF Research";
    }
  }

  function setCanvasOpen(open, targetTab) {
    const hasContent = Boolean(state.activeDetail || state.rfAnalysis || state.skillRun);
    state.canvasOpen = Boolean(open) && (hasContent || Boolean(targetTab));
    el.canvasPanel.classList.toggle("open", state.canvasOpen);
    el.canvasResizer.classList.toggle("hidden", !state.canvasOpen || window.innerWidth < 1024);
    el.canvasPanel.setAttribute("aria-hidden", state.canvasOpen ? "false" : "true");
    if (!state.canvasOpen) {
      if (state.canvasFullscreen) {
        setCanvasFullscreen(false);
      }
      if (state.lmatchAnimRaf) {
        window.cancelAnimationFrame(state.lmatchAnimRaf);
        state.lmatchAnimRaf = null;
      }
      if (state.rfHoverRaf) {
        window.cancelAnimationFrame(state.rfHoverRaf);
        state.rfHoverRaf = null;
      }
      pauseMotionFrame();
    }
    if (targetTab) {
      switchCanvasTab(targetTab);
    } else if (state.canvasOpen && state.canvasTab === "motion" && state.activeDetail) {
      resumeMotionFrame();
    }
    if (state.canvasOpen && state.canvasTab === "smith" && state.rfAnalysis) {
      window.setTimeout(() => {
        if (state.canvasOpen && state.canvasTab === "smith" && state.rfAnalysis) {
          drawSmithAndSweep();
          if (el.showLMatchToggle.checked && !state.lmatchAnimRaf) {
            startLMatchAnimation();
          }
        }
      }, 240);
    }
    updateCanvasChipLabels();
  }

  function setCanvasFullscreen(fs) {
    state.canvasFullscreen = Boolean(fs);
    el.canvasPanel.classList.toggle("is-fullscreen", state.canvasFullscreen);
    if (state.canvasFullscreen) {
      el.fullscreenIcon.innerHTML =
        '<polyline points="4 14 10 14 10 20"/>' +
        '<polyline points="20 10 14 10 14 4"/>' +
        '<line x1="14" y1="10" x2="21" y2="3"/>' +
        '<line x1="3" y1="21" x2="10" y2="14"/>';
      el.canvasFullscreenBtn.title = "Exit fullscreen (Esc)";
    } else {
      el.fullscreenIcon.innerHTML =
        '<polyline points="15 3 21 3 21 9"/>' +
        '<polyline points="9 21 3 21 3 15"/>' +
        '<line x1="21" y1="3" x2="14" y2="10"/>' +
        '<line x1="3" y1="21" x2="10" y2="14"/>';
      el.canvasFullscreenBtn.title = "Toggle fullscreen";
    }
    if (state.canvasTab === "smith" && state.rfAnalysis) {
      window.setTimeout(drawSmithAndSweep, 80);
    }
  }

  function initCanvasResizer() {
    let dragging = false;
    el.canvasResizer.addEventListener("mousedown", (evt) => {
      if (window.innerWidth < 1024) return;
      evt.preventDefault();
      dragging = true;
      el.canvasResizer.classList.add("dragging");
      el.canvasPanel.classList.add("resizing");
      document.body.style.cursor = "col-resize";
    });

    window.addEventListener("mousemove", (evt) => {
      if (!dragging) return;
      const rect = el.workspace.getBoundingClientRect();
      if (rect.width <= 0) return;
      const rightWidth = rect.right - evt.clientX;
      const pct = (rightWidth / rect.width) * 100;
      applyCanvasWidthPct(pct);
      if (state.canvasTab === "smith" && state.rfAnalysis) {
        drawSmithAndSweep();
      }
    });

    window.addEventListener("mouseup", () => {
      if (!dragging) return;
      dragging = false;
      el.canvasResizer.classList.remove("dragging");
      el.canvasPanel.classList.remove("resizing");
      document.body.style.cursor = "";
    });
  }

  // ---------------------------------------------------------------------------
  // Accessible One-Click On-Demand Export Toolbar
  // ---------------------------------------------------------------------------
  function triggerBrowserDownload(url, filename) {
    const link = document.createElement("a");
    link.href = url;
    if (filename) link.setAttribute("download", filename);
    link.style.display = "none";
    document.body.appendChild(link);
    link.click();
    window.setTimeout(() => link.remove(), 250);
  }

  async function copyTextToClipboard(text) {
    if (navigator.clipboard && navigator.clipboard.writeText) {
      await navigator.clipboard.writeText(text);
      return;
    }
    const ta = document.createElement("textarea");
    ta.value = text;
    ta.style.position = "fixed";
    ta.style.left = "-9999px";
    document.body.appendChild(ta);
    ta.select();
    document.execCommand("copy");
    ta.remove();
  }

  async function handleExportAction(fmtKey) {
    const targetSlug = state.activeSlug;
    if (!targetSlug) return;

    if (state.buildingFormats.has(fmtKey)) return;
    state.buildingFormats.add(fmtKey);
    syncAllExportToolbars();

    if (fmtKey === "copy_md") {
      try {
        let mdText = state.activeDetail && state.activeDetail.markdown_text;
        if (!mdText) {
          const resp = await apiFetch(`/api/export/${encodeURIComponent(targetSlug)}/md`, { method: "POST" });
          const data = await resp.json().catch(() => ({}));
          if (resp.status === 402 && data.upgrade_required) {
            openPlansModal(data.detail);
            return;
          }
          if (!resp.ok) throw new Error(data.detail || "Failed to generate Markdown");
          mdText = data.markdown_text || "";
          if (state.activeSlug === targetSlug && state.activeDetail) {
            state.activeDetail.markdown_text = mdText;
          }
        }
        await copyTextToClipboard(mdText);
        showToast("Copied Markdown study guide to clipboard.", "success");
      } catch (err) {
        showToast(err.message || "Could not copy Markdown.", "error");
      } finally {
        state.buildingFormats.delete(fmtKey);
        syncAllExportToolbars();
      }
      return;
    }

    const spec = EXPORT_BUTTONS.find((b) => b.key === fmtKey);
    showToast(spec ? spec.building : `Building ${fmtKey.toUpperCase()}...`, "info");

    try {
      const resp = await apiFetch(`/api/export/${encodeURIComponent(targetSlug)}/${encodeURIComponent(fmtKey)}`, {
        method: "POST",
      });
      const payload = await resp.json().catch(() => ({}));
      if (resp.status === 402 && payload.upgrade_required) {
        openPlansModal(payload.detail);
        return;
      }
      if (!resp.ok) {
        throw new Error(payload.detail || `Failed to build ${fmtKey.toUpperCase()} (${resp.status})`);
      }

      if (state.activeSlug === targetSlug && state.activeDetail) {
        if (!state.activeDetail.downloads) state.activeDetail.downloads = {};
        state.activeDetail.downloads[fmtKey] = {
          format: fmtKey,
          label: payload.label,
          filename: payload.filename,
          media_type: payload.media_type,
          url: payload.download_url,
          size_bytes: payload.size_bytes,
          available: true,
        };
      }

      triggerBrowserDownload(payload.download_url, `${targetSlug}_${payload.filename}`);
      showToast(
        `${payload.label} ready (${formatSize(payload.size_bytes)}) — download started.`,
        "success"
      );
    } catch (err) {
      showToast(err.message || `Export failed for ${fmtKey.toUpperCase()}.`, "error");
    } finally {
      state.buildingFormats.delete(fmtKey);
      syncAllExportToolbars();
    }
  }

  function populateExportToolbar(container) {
    if (!container) return;
    const downloads = (state.activeDetail && state.activeDetail.downloads) || {};
    container.innerHTML = "";

    EXPORT_BUTTONS.forEach((spec) => {
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = "export-btn";
      btn.setAttribute("data-export", spec.key);
      btn.setAttribute("aria-label", spec.aria);

      const isBuilding = state.buildingFormats.has(spec.key);
      const info = downloads[spec.key];
      const isReady = Boolean(info && info.available);

      if (isBuilding) {
        btn.classList.add("building");
        btn.disabled = true;
        btn.innerHTML = `<span class="btn-spinner" aria-hidden="true"></span><span>${escapeHtml(spec.building)}</span>`;
      } else if (spec.key === "copy_md") {
        btn.innerHTML = `${copySvg()}<span>${escapeHtml(spec.label)}</span>`;
      } else {
        if (isReady) btn.classList.add("ready");
        const dot = isReady ? '<span class="ready-dot" aria-hidden="true"></span>' : "";
        btn.innerHTML = `${dot}${downloadSvg()}<span>${escapeHtml(spec.label)}</span>`;
        if (isReady && info.size_bytes) {
          btn.title = `${spec.label} (${formatSize(info.size_bytes)} — ready)`;
        } else {
          btn.title = `${spec.label} (builds on demand)`;
        }
      }

      btn.addEventListener("click", () => handleExportAction(spec.key));
      container.appendChild(btn);
    });
  }

  function syncAllExportToolbars() {
    document.querySelectorAll(".export-toolbar").forEach((bar) => {
      populateExportToolbar(bar);
    });
  }

  function renderDownloadCardsHtml(downloadsList) {
    if (!Array.isArray(downloadsList) || downloadsList.length === 0) return "";
    return downloadsList
      .map(
        (d) => `
        <a class="download-card" href="${escapeHtml(d.download_url || d.url)}" download="${escapeHtml(d.filename || "")}" aria-label="Download ${escapeHtml(d.label || d.format)}">
          <span class="download-card-icon" aria-hidden="true">${downloadSvg()}</span>
          <span class="download-card-meta">
            <span class="download-card-title">Download ${escapeHtml(d.label || d.format.toUpperCase())}</span>
            <span class="download-card-sub">${escapeHtml(d.filename || "")} &middot; ${escapeHtml(formatSize(d.size_bytes))}</span>
          </span>
        </a>`
      )
      .join("");
  }

  function renderThinkingDrawerHtml(thinkingSummary, aiMode, modelName) {
    if (!thinkingSummary || !thinkingSummary.trim()) return "";
    const pillLabel =
      aiMode === "gemini_thinking"
        ? `Gemini Thinking · ${modelName || "gemini"}`
        : aiMode === "openai_chatgpt"
        ? `ChatGPT · ${modelName || "gpt-4o"}`
        : aiMode === "groq_fast"
        ? `Groq Fast · ${modelName || "llama"}`
        : aiMode === "openrouter_reasoning"
        ? `OpenRouter · ${modelName || "model"}`
        : aiMode === "pro_skill"
        ? "RF Pro Skill Engine"
        : aiMode === "export_action"
        ? "On-Demand Export"
        : "Offline Analytical Trace";

    return `
      <details class="thinking-drawer">
        <summary class="thinking-summary">
          <span class="thinking-summary-left">
            <span class="thinking-spark">${sparkleSvg(14)}</span>
            <span class="thinking-label">Show thinking</span>
            <span class="thinking-model-pill">${escapeHtml(pillLabel)}</span>
          </span>
          ${chevronSvg()}
        </summary>
        <div class="thinking-content">${escapeHtml(thinkingSummary)}</div>
      </details>
    `;
  }

  function wireThinkingDrawerLabels(root) {
    (root || document).querySelectorAll(".thinking-drawer").forEach((detailsEl) => {
      if (detailsEl.dataset.wired) return;
      detailsEl.dataset.wired = "1";
      detailsEl.addEventListener("toggle", () => {
        const lbl = detailsEl.querySelector(".thinking-label");
        if (lbl) lbl.textContent = detailsEl.open ? "Hide thinking" : "Show thinking";
      });
    });
  }

  // ---------------------------------------------------------------------------
  // Interactive 60 fps HiDPI Canvas Smith Chart & Multi-Port S-Parameter Sweep
  // ---------------------------------------------------------------------------
  function smithPalette() {
    const dark = state.theme === "dark";
    return {
      bg: getCssToken("--bg", dark ? "#09090B" : "#FAF9F6"),
      grid: getCssToken("--border", dark ? "#262830" : "#DCD5C7"),
      gridBold: getCssToken("--border-strong", dark ? "#363946" : "#C5BAA6"),
      text: getCssToken("--text", dark ? "#F4F4F6" : "#141417"),
      muted: getCssToken("--text-muted", dark ? "#9CA3AF" : "#52525B"),
      raw: getCssToken("--rf-s11", dark ? "#F5C518" : "#B8860B"),
      matched: getCssToken("--rf-matched", dark ? "#34D399" : "#059669"),
      s21: getCssToken("--rf-s21", dark ? "#22D3EE" : "#0284C7"),
      s31: getCssToken("--rf-s31", dark ? "#34D399" : "#059669"),
      s41: getCssToken("--rf-s41", dark ? "#A78BFA" : "#7C3AED"),
      amber: getCssToken("--amber", dark ? "#F5C518" : "#B8860B"),
      crimson: getCssToken("--danger", dark ? "#F87171" : "#DC2626"),
    };
  }

  function resizeHiDpiCanvas(canvas) {
    const wrap = canvas.parentElement;
    if (!wrap) return { w: 320, h: 320 };
    const rect = wrap.getBoundingClientRect();
    const dpr = Math.min(window.devicePixelRatio || 1, 2.5);
    const w = Math.max(240, Math.floor(rect.width));
    const h = Math.max(200, Math.floor(rect.height));
    if (canvas.width !== Math.floor(w * dpr) || canvas.height !== Math.floor(h * dpr)) {
      canvas.width = Math.floor(w * dpr);
      canvas.height = Math.floor(h * dpr);
    }
    const ctx = canvas.getContext("2d");
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    return { w, h, ctx };
  }

  function drawSmithChart() {
    const analysis = state.rfAnalysis;
    if (!analysis || !el.smithCanvas) return;
    const { w, h, ctx } = resizeHiDpiCanvas(el.smithCanvas);
    if (!ctx) return;
    const pal = smithPalette();

    ctx.fillStyle = pal.bg;
    ctx.fillRect(0, 0, w, h);

    const cx = w * 0.5;
    const cy = h * 0.5;
    const rad = Math.min(w, h) * 0.41;

    const toXY = (re, im) => [cx + re * rad, cy - im * rad];

    ctx.save();
    ctx.beginPath();
    ctx.arc(cx, cy, rad, 0, 2 * Math.PI);
    ctx.clip();

    [0.2, 0.5, 1.0, 2.0, 5.0].forEach((rVal) => {
      const cRe = rVal / (1 + rVal);
      const rRad = rad / (1 + rVal);
      ctx.strokeStyle = rVal === 1.0 ? pal.gridBold : pal.grid;
      ctx.lineWidth = rVal === 1.0 ? 1.3 : 0.9;
      ctx.beginPath();
      ctx.arc(cx + cRe * rad, cy, rRad, 0, 2 * Math.PI);
      ctx.stroke();
    });

    [0.2, 0.5, 1.0, 2.0].forEach((xVal) => {
      [xVal, -xVal].forEach((x) => {
        const xRad = rad / Math.abs(x);
        const arcCx = cx + rad;
        const arcCy = cy - (1 / x) * rad;
        ctx.strokeStyle = pal.grid;
        ctx.lineWidth = 0.9;
        ctx.beginPath();
        ctx.arc(arcCx, arcCy, xRad, 0, 2 * Math.PI);
        ctx.stroke();
      });
    });

    ctx.save();
    ctx.strokeStyle = pal.muted;
    ctx.lineWidth = 1;
    ctx.setLineDash([4, 4]);
    ctx.beginPath();
    ctx.arc(cx - 0.5 * rad, cy, 0.5 * rad, 0, 2 * Math.PI);
    ctx.stroke();
    ctx.restore();

    ctx.strokeStyle = pal.gridBold;
    ctx.lineWidth = 1.1;
    ctx.beginPath();
    ctx.moveTo(cx - rad, cy);
    ctx.lineTo(cx + rad, cy);
    ctx.stroke();
    ctx.restore();

    ctx.strokeStyle = pal.text;
    ctx.lineWidth = 1.6;
    ctx.beginPath();
    ctx.arc(cx, cy, rad, 0, 2 * Math.PI);
    ctx.stroke();

    ctx.fillStyle = pal.muted;
    ctx.beginPath();
    ctx.arc(cx, cy, 3, 0, 2 * Math.PI);
    ctx.fill();

    const smithPts = (analysis.sweeps && analysis.sweeps.smith_raw) || [];
    if (smithPts.length > 0) {
      ctx.strokeStyle = pal.raw;
      ctx.lineWidth = 2.5;
      ctx.beginPath();
      smithPts.forEach((pt, idx) => {
        const [px, py] = toXY(pt.re, pt.im);
        if (idx === 0) ctx.moveTo(px, py);
        else ctx.lineTo(px, py);
      });
      ctx.stroke();

      const [sx, sy] = toXY(smithPts[0].re, smithPts[0].im);
      ctx.fillStyle = pal.raw;
      ctx.beginPath();
      ctx.arc(sx, sy, 4, 0, 2 * Math.PI);
      ctx.fill();
    }

    const kpis = analysis.kpis || {};
    if (typeof kpis.gamma_real === "number" && typeof kpis.gamma_imag === "number") {
      const [fx, fy] = toXY(kpis.gamma_real, kpis.gamma_imag);
      ctx.fillStyle = pal.amber;
      ctx.strokeStyle = pal.bg;
      ctx.lineWidth = 1.5;
      ctx.beginPath();
      ctx.arc(fx, fy, 5.5, 0, 2 * Math.PI);
      ctx.fill();
      ctx.stroke();
    }

    const lmatch = analysis.l_match || {};
    const traj = lmatch.smith_trajectory || [];
    if (el.showLMatchToggle.checked && traj.length > 1) {
      const totalSegs = traj.length - 1;
      const prog = Math.min(1, state.lmatchAnimPhase);
      const exactIdx = prog * totalSegs;
      const maxIdx = Math.floor(exactIdx);
      const frac = exactIdx - maxIdx;

      ctx.strokeStyle = pal.matched;
      ctx.lineWidth = 2.8;
      ctx.beginPath();
      const [tx0, ty0] = toXY(traj[0].re, traj[0].im);
      ctx.moveTo(tx0, ty0);
      for (let i = 1; i <= maxIdx; i += 1) {
        const [tx, ty] = toXY(traj[i].re, traj[i].im);
        ctx.lineTo(tx, ty);
      }
      let headRe = traj[Math.min(maxIdx, totalSegs)].re;
      let headIm = traj[Math.min(maxIdx, totalSegs)].im;
      if (maxIdx < totalSegs) {
        const a = traj[maxIdx];
        const b = traj[maxIdx + 1];
        headRe = a.re + (b.re - a.re) * frac;
        headIm = a.im + (b.im - a.im) * frac;
        const [hx, hy] = toXY(headRe, headIm);
        ctx.lineTo(hx, hy);
      }
      ctx.stroke();

      const [dotX, dotY] = toXY(headRe, headIm);
      ctx.fillStyle = pal.matched;
      ctx.beginPath();
      ctx.arc(dotX, dotY, 6, 0, 2 * Math.PI);
      ctx.fill();
    }

    if (state.rfHoverIdx >= 0 && state.rfHoverIdx < smithPts.length) {
      const hp = smithPts[state.rfHoverIdx];
      const [hx, hy] = toXY(hp.re, hp.im);
      ctx.strokeStyle = pal.crimson;
      ctx.lineWidth = 1.6;
      ctx.beginPath();
      ctx.arc(hx, hy, 7.5, 0, 2 * Math.PI);
      ctx.stroke();
    }

    ctx.fillStyle = pal.muted;
    ctx.font = "600 11px sans-serif";
    ctx.textAlign = "left";
    ctx.fillText("Short", cx - rad - 4, cy - 8);
    ctx.textAlign = "right";
    ctx.fillText("Open", cx + rad + 4, cy - 8);
  }

  function drawSweepChart() {
    const analysis = state.rfAnalysis;
    if (!analysis || !el.sweepCanvas) return;
    const { w, h, ctx } = resizeHiDpiCanvas(el.sweepCanvas);
    if (!ctx) return;
    const pal = smithPalette();

    ctx.fillStyle = pal.bg;
    ctx.fillRect(0, 0, w, h);

    const sweeps = analysis.sweeps || {};
    const freqs = sweeps.freqs_ghz || [];
    const s11 = sweeps.s11_db || [];
    const s21 = Array.isArray(sweeps.s21_db) ? sweeps.s21_db : null;
    const s31 = Array.isArray(sweeps.s31_db) ? sweeps.s31_db : null;
    const s41 = Array.isArray(sweeps.s41_db) ? sweeps.s41_db : null;
    const matched = (analysis.l_match && analysis.l_match.matched_s11_db_sweep) || null;
    if (freqs.length < 2) return;

    const padL = 46;
    const padR = 16;
    const padT = 28;
    const padB = 34;
    const pw = Math.max(80, w - padL - padR);
    const ph = Math.max(80, h - padT - padB);

    const fMin = freqs[0];
    const fMax = freqs[freqs.length - 1];
    const yMin = -45;
    const yMax = 0;

    const fToX = (f) => padL + ((f - fMin) / Math.max(1e-6, fMax - fMin)) * pw;
    const dbToY = (db) => {
      const clamped = Math.max(yMin, Math.min(yMax, db));
      return padT + ((yMax - clamped) / (yMax - yMin)) * ph;
    };

    ctx.strokeStyle = pal.grid;
    ctx.lineWidth = 1;
    [0, -10, -20, -30, -40].forEach((db) => {
      const y = dbToY(db);
      ctx.beginPath();
      ctx.moveTo(padL, y);
      ctx.lineTo(padL + pw, y);
      ctx.stroke();
      ctx.fillStyle = pal.muted;
      ctx.font = "11px monospace";
      ctx.textAlign = "right";
      ctx.fillText(`${db}`, padL - 6, y + 4);
    });

    ctx.save();
    ctx.strokeStyle = pal.amber;
    ctx.setLineDash([5, 4]);
    ctx.lineWidth = 1.2;
    const y10 = dbToY(-10);
    ctx.beginPath();
    ctx.moveTo(padL, y10);
    ctx.lineTo(padL + pw, y10);
    ctx.stroke();
    ctx.restore();

    const plotCurve = (vals, color, lineW, dash) => {
      if (!vals || vals.length !== freqs.length) return;
      ctx.save();
      ctx.strokeStyle = color;
      ctx.lineWidth = lineW;
      if (dash) ctx.setLineDash(dash);
      ctx.beginPath();
      freqs.forEach((f, i) => {
        const px = fToX(f);
        const py = dbToY(vals[i]);
        if (i === 0) ctx.moveTo(px, py);
        else ctx.lineTo(px, py);
      });
      ctx.stroke();
      ctx.restore();
    };

    plotCurve(s11, pal.raw, 2.4, null);
    if (el.showLMatchToggle.checked && matched) {
      plotCurve(matched, pal.matched, 2.2, [6, 3]);
    }
    if (s21) plotCurve(s21, pal.s21, 1.9, null);
    if (s31) plotCurve(s31, pal.s31, 1.9, null);
    if (s41) plotCurve(s41, pal.s41, 1.9, null);

    if (state.rfHoverIdx >= 0 && state.rfHoverIdx < freqs.length) {
      const hx = fToX(freqs[state.rfHoverIdx]);
      ctx.strokeStyle = pal.crimson;
      ctx.lineWidth = 1.2;
      ctx.beginPath();
      ctx.moveTo(hx, padT);
      ctx.lineTo(hx, padT + ph);
      ctx.stroke();
    }

    ctx.fillStyle = pal.muted;
    ctx.font = "11px monospace";
    ctx.textAlign = "left";
    ctx.fillText(`${fMin.toFixed(2)} GHz`, padL, h - 10);
    ctx.textAlign = "right";
    ctx.fillText(`${fMax.toFixed(2)} GHz`, padL + pw, h - 10);

    // Dynamic Multi-Port Legend
    const legendItems = [{ label: "S11", color: pal.raw }];
    if (el.showLMatchToggle.checked && matched) {
      legendItems.push({ label: "Matched", color: pal.matched });
    }
    if (s21) legendItems.push({ label: "S21", color: pal.s21 });
    if (s31) legendItems.push({ label: "S31", color: pal.s31 });
    if (s41) legendItems.push({ label: "S41", color: pal.s41 });

    ctx.font = "600 10.5px monospace";
    ctx.textAlign = "left";
    let lx = padL + 4;
    const ly = 15;
    legendItems.forEach((item) => {
      ctx.fillStyle = item.color;
      ctx.fillRect(lx, ly - 7, 10, 3);
      ctx.fillText(item.label, lx + 14, ly);
      lx += 14 + ctx.measureText(item.label).width + 12;
    });
  }

  function drawSmithAndSweep() {
    drawSmithChart();
    drawSweepChart();
  }

  function startLMatchAnimation() {
    if (state.lmatchAnimRaf) {
      window.cancelAnimationFrame(state.lmatchAnimRaf);
      state.lmatchAnimRaf = null;
    }
    state.lmatchAnimPhase = 0;
    let lastTs = null;
    const step = (ts) => {
      if (!state.rfAnalysis || !el.showLMatchToggle.checked || state.canvasTab !== "smith" || !state.canvasOpen) {
        state.lmatchAnimRaf = null;
        return;
      }
      if (lastTs === null) lastTs = ts;
      const dt = Math.min(0.05, (ts - lastTs) / 1000);
      lastTs = ts;
      state.lmatchAnimPhase = (state.lmatchAnimPhase + dt * 0.45) % 1.25;
      drawSmithChart();
      state.lmatchAnimRaf = window.requestAnimationFrame(step);
    };
    state.lmatchAnimRaf = window.requestAnimationFrame(step);
  }

  function renderTouchstoneAnalysis(analysis) {
    state.rfAnalysis = analysis;
    state.rfHoverIdx = -1;
    el.smithFilenameBadge.textContent = `${analysis.filename} (${analysis.n_ports}-Port)`;
    el.smithZ0Label.textContent = String(analysis.z0_ohm || 50);
    el.smithEmptyState.classList.add("hidden");
    el.smithDataContainer.classList.remove("hidden");

    const k = analysis.kpis || {};
    const tiles = [
      { label: "Resonance f0", value: `${Number(k.f0_ghz || 0).toFixed(3)} GHz` },
      { label: "Min |S11|", value: `${Number(k.min_s11_db || 0).toFixed(2)} dB` },
      { label: "VSWR @ f0", value: `${Number(k.vswr_at_f0 || 1).toFixed(2)} : 1` },
      { label: "-10 dB BW", value: `${Number(k.bw_10db_mhz || 0).toFixed(1)} MHz (${Number(k.bw_10db_pct || 0).toFixed(1)}%)` },
      { label: "Z_in(f0)", value: `${Number(k.z_in_real_ohm || 0).toFixed(1)} ${k.z_in_imag_ohm >= 0 ? "+" : "-"} j${Math.abs(Number(k.z_in_imag_ohm || 0)).toFixed(1)} Ω` },
    ];

    if (analysis.n_ports === 2) {
      tiles.push({ label: "Isolation |S21| @ f0", value: `${Number(k.isolation_at_f0_db || 0).toFixed(2)} dB` });
      tiles.push({ label: "ECC @ f0", value: `${Number(k.ecc_at_f0 || 0).toFixed(4)}` });
      if (typeof k.dg_at_f0_db === "number") {
        tiles.push({ label: "Diversity Gain (DG)", value: `${Number(k.dg_at_f0_db).toFixed(3)} dB` });
      }
    } else if (analysis.n_ports >= 4) {
      const worstIso =
        typeof k.worst_isolation_at_f0_db === "number"
          ? k.worst_isolation_at_f0_db
          : k.isolation_at_f0_db;
      tiles.push({ label: "Worst Isolation @ f0", value: `${Number(worstIso || 0).toFixed(2)} dB` });
      tiles.push({
        label: "S21 / S31 / S41 Iso",
        value: `${Number(k.isolation_at_f0_db || 0).toFixed(1)} / ${Number(k.isolation_31_at_f0_db || 0).toFixed(1)} / ${Number(k.isolation_41_at_f0_db || 0).toFixed(1)} dB`,
      });
      const maxEcc = typeof k.max_ecc_at_f0 === "number" ? k.max_ecc_at_f0 : k.ecc_at_f0;
      const minDg = typeof k.min_dg_at_f0_db === "number" ? k.min_dg_at_f0_db : k.dg_at_f0_db;
      tiles.push({ label: "Max ECC @ f0", value: `${Number(maxEcc || 0).toFixed(4)}` });
      tiles.push({ label: "Diversity Gain (DG)", value: `${Number(minDg || 0).toFixed(3)} dB` });
    }

    el.smithKpiGrid.innerHTML = tiles
      .map((t) => `<div class="kpi-tile"><div class="kpi-label">${escapeHtml(t.label)}</div><div class="kpi-val">${escapeHtml(t.value)}</div></div>`)
      .join("");

    const lm = analysis.l_match || {};
    const ser = lm.series_component || {};
    const sh = lm.shunt_component || {};
    const adviceHtml = (analysis.matching_advice || []).map((a) => `<li>${escapeHtml(a)}</li>`).join("");
    el.lmatchReadoutCard.innerHTML = `
      <h4>L-Section Lumped Matching Network @ ${Number(k.f0_ghz || 0).toFixed(3)} GHz</h4>
      <div class="lmatch-components-row">
        <div class="kpi-tile"><div class="kpi-label">Topology</div><div class="kpi-val">${escapeHtml(lm.topology || "L-Match")}</div></div>
        <div class="kpi-tile"><div class="kpi-label">Series ${escapeHtml(ser.type || "")}</div><div class="kpi-val">${escapeHtml(ser.value)} ${escapeHtml(ser.unit || "")}</div></div>
        <div class="kpi-tile"><div class="kpi-label">Shunt ${escapeHtml(sh.type || "")}</div><div class="kpi-val">${escapeHtml(sh.value)} ${escapeHtml(sh.unit || "")}</div></div>
        <div class="kpi-tile"><div class="kpi-label">Matched |S11| / VSWR (ideal)</div><div class="kpi-val">${escapeHtml(lm.matched_s11_display || (Number(lm.matched_s11_db_at_f0 || 0) < -50 ? "< -50 dB" : `${Number(lm.matched_s11_db_at_f0 || 0).toFixed(1)} dB`))} (${Number(lm.matched_vswr_at_f0 || 1).toFixed(2)}:1)</div></div>
        ${Number(lm.e24_l_nh || 0) > 0 && Number(lm.e24_c_pf || 0) > 0 ? `<div class="kpi-tile"><div class="kpi-label">Nearest E24 SMD (realistic)</div><div class="kpi-val">L ${Number(lm.e24_l_nh)} nH, C ${Number(lm.e24_c_pf)} pF &rarr; ${Number(lm.e24_matched_s11_db_at_f0 || 0).toFixed(1)} dB (${Number(lm.e24_matched_vswr_at_f0 || 1).toFixed(2)}:1)</div></div>` : ""}
      </div>
      ${adviceHtml ? `<ul class="bullet-list">${adviceHtml}</ul>` : ""}
    `;

    setCanvasOpen(true, "smith");
    drawSmithAndSweep();
    startLMatchAnimation();
  }

  function updateTouchstoneHover(idx) {
    const analysis = state.rfAnalysis;
    if (!analysis || idx < 0) return;
    const pts = (analysis.sweeps && analysis.sweeps.smith_raw) || [];
    if (idx >= pts.length) return;
    state.rfHoverIdx = idx;
    const p = pts[idx];
    const sign = p.z_im >= 0 ? "+" : "-";
    el.smithHoverReadout.textContent = `${p.f_ghz.toFixed(3)} GHz | Zin=${p.z_re.toFixed(1)}${sign}j${Math.abs(p.z_im).toFixed(1)} Ω | VSWR=${p.vswr.toFixed(2)}`;

    const sw = analysis.sweeps || {};
    let sweepTxt = `${p.f_ghz.toFixed(3)} GHz | S11=${p.s11_db.toFixed(2)} dB`;
    if (Array.isArray(sw.s21_db) && typeof sw.s21_db[idx] === "number") {
      sweepTxt += ` | S21=${sw.s21_db[idx].toFixed(1)}`;
    }
    if (Array.isArray(sw.s31_db) && typeof sw.s31_db[idx] === "number") {
      sweepTxt += ` | S31=${sw.s31_db[idx].toFixed(1)}`;
    }
    if (Array.isArray(sw.s41_db) && typeof sw.s41_db[idx] === "number") {
      sweepTxt += ` | S41=${sw.s41_db[idx].toFixed(1)}`;
    }
    el.sweepHoverReadout.textContent = sweepTxt;
    drawSmithAndSweep();
  }

  async function analyzeTouchstonePayload(filename, content) {
    showError("");
    showToast(`Analyzing ${filename}...`, "info");
    try {
      const resp = await apiFetch("/api/rf/analyze", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          filename,
          content,
          project_id: state.activeProjectId || null,
        }),
      });
      const data = await resp.json().catch(() => ({}));
      if (resp.status === 402 && data.upgrade_required) {
        openPlansModal(data.detail);
        return;
      }
      if (!resp.ok) throw new Error(data.detail || `Analysis failed (${resp.status})`);
      if (state.activeWorkspace !== "chat") {
        switchWorkspace("chat");
      }
      renderTouchstoneAnalysis(data);
      if (state.activeProjectId) fetchProjects();
      showToast(`Touchstone ${filename} (${data.n_ports}-Port) analyzed & L-match solved.`, "success");
    } catch (err) {
      showToast(err.message || "Touchstone analysis failed.", "error");
    }
  }

  async function loadTouchstoneSample(sampleKey) {
    showError("");
    try {
      const resp = await apiFetch(`/api/rf/sample/${encodeURIComponent(sampleKey)}`);
      const data = await resp.json().catch(() => ({}));
      if (resp.status === 402 && data.upgrade_required) {
        openPlansModal(data.detail);
        return;
      }
      if (!resp.ok) throw new Error(data.detail || `Could not load sample (${resp.status})`);
      await analyzeTouchstonePayload(data.filename, data.content);
    } catch (err) {
      showToast(err.message || "Could not load Touchstone sample.", "error");
    }
  }

  // ---------------------------------------------------------------------------
  // Pro Skill / PyAEDT Script Canvas
  // ---------------------------------------------------------------------------
  function renderVerifiedCalculationsHtml(vc) {
    if (!vc || !vc.outputs) return "";
    const entries = Object.entries(vc.outputs).filter(([, v]) => v !== null && v !== undefined && v !== "");
    const tiles = entries
      .slice(0, 12)
      .map(
        ([k, v]) =>
          `<div class="kpi-tile"><div class="kpi-label">${escapeHtml(k)}</div><div class="kpi-val">${escapeHtml(String(v))}</div></div>`
      )
      .join("");
    const eqs = Array.isArray(vc.equations)
      ? `<div class="verified-calcs-eqs">${vc.equations.slice(0, 3).map((eq) => `<div>${escapeHtml(eq)}</div>`).join("")}</div>`
      : "";
    return `
      <div class="verified-calcs-head">
        <span class="verified-calcs-title">Verified Python Calculations &mdash; ${escapeHtml(vc.title || vc.calculator_name || "RF Calculator")}</span>
        <span class="ws-badge ws-badge-ok">NumPy / Exact</span>
      </div>
      <div class="verified-calcs-grid">${tiles}</div>
      ${eqs}
    `;
  }

  function renderSkillResult(result) {
    state.skillRun = result;
    el.skillEmptyState.classList.add("hidden");
    el.skillResultContainer.classList.remove("hidden");
    el.skillResultTitle.textContent = result.title || result.skill_name || "RF Pro Skill Output";
    el.skillFilenameBadge.textContent = result.artifact_filename || result.skill_id || "skill";
    el.skillCodeViewer.textContent = result.artifact_content || result.markdown || "";
    const hasDownload = Boolean(result.download_url || result.artifact_content);
    el.downloadSkillFileBtn.classList.toggle("hidden", !hasDownload);

    if (el.skillVerifiedCalcsCard) {
      if (result.verified_calculations && result.verified_calculations.outputs) {
        el.skillVerifiedCalcsCard.innerHTML = renderVerifiedCalculationsHtml(result.verified_calculations);
        el.skillVerifiedCalcsCard.classList.remove("hidden");
      } else {
        el.skillVerifiedCalcsCard.innerHTML = "";
        el.skillVerifiedCalcsCard.classList.add("hidden");
      }
    }

    const params = result.parameters || {};
    el.skillParamsGrid.innerHTML = Object.entries(params)
      .map(
        ([k, v]) =>
          `<div class="kpi-tile"><div class="kpi-label">${escapeHtml(k)}</div><div class="kpi-val">${escapeHtml(Array.isArray(v) ? v.join(", ") : String(v))}</div></div>`
      )
      .join("");

    const checklist = result.checklist || [];
    el.skillChecklistList.innerHTML = checklist.map((c) => `<li>${escapeHtml(c)}</li>`).join("");

    setCanvasOpen(true, "skill");
  }

  async function submitProSkill(query, explicitSkillId) {
    if (state.activeWorkspace !== "chat") {
      switchWorkspace("chat");
    }
    const isFollowup = Boolean(state.activeSlug);
    if (isFollowup) {
      const pendingBubble = document.createElement("div");
      pendingBubble.className = "user-turn pending-user-turn";
      pendingBubble.innerHTML = `<div class="user-bubble">${escapeHtml(query)}</div>`;
      el.followupTurns.appendChild(pendingBubble);
    } else {
      el.userPromptBubble.textContent = query;
    }
    startProgressIndicator(query, isFollowup);
    el.promptInput.value = "";
    autoResizePromptInput();
    updateSendButtonState();

    try {
      const resp = await apiFetch("/api/skills/run", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          query,
          skill_id: explicitSkillId || null,
          provider: state.aiProvider,
          model: state.aiModel,
          project_id: state.activeProjectId || null,
        }),
      });
      const payload = await resp.json().catch(() => ({}));
      if (resp.status === 402 && payload.upgrade_required) {
        stopProgressIndicator();
        el.followupTurns.querySelectorAll(".pending-user-turn").forEach((n) => n.remove());
        openPlansModal(payload.detail);
        return;
      }
      if (!resp.ok) throw new Error(payload.detail || `Skill failed (${resp.status})`);

      stopProgressIndicator();
      el.followupTurns.querySelectorAll(".pending-user-turn").forEach((n) => n.remove());
      surfaceAiErrorIfAny(payload);

      const turn = {
        role: "assistant",
        text: payload.markdown || `Generated **${payload.title}** in the Pro Skill / PyAEDT Canvas.`,
        thinking_summary: payload.thinking_summary || "",
        ai_mode: "pro_skill",
        model: payload.skill_id || "rf_pro",
        citations: payload.citations || [],
        generated_downloads: payload.download_url
          ? [{ label: payload.artifact_filename || "Script", filename: payload.artifact_filename, download_url: payload.download_url, size_bytes: (payload.artifact_content || "").length }]
          : [],
      };

      if (!isFollowup) {
        el.assistantTurn.classList.remove("hidden");
        el.responseTitle.textContent = payload.title || "RF Pro Skill";
        el.responseMeta.innerHTML = `<span class="meta-pill">${escapeHtml(payload.skill_name || "Pro Skill")}</span>`;
        el.initialThinkingSlot.innerHTML = renderThinkingDrawerHtml(turn.thinking_summary, turn.ai_mode, turn.model);
        wireThinkingDrawerLabels(el.initialThinkingSlot);
        el.initialDeepMarkdown.innerHTML = renderMarkdownToHtml(turn.text);
        el.initialDeepMarkdown.classList.remove("hidden");
        const citesHtml = renderCitationsHtml(turn.citations);
        el.initialCitationsSlot.innerHTML = citesHtml;
        el.initialCitationsSlot.classList.toggle("hidden", !citesHtml);
        el.initialDownloadCards.innerHTML = renderDownloadCardsHtml(turn.generated_downloads);
        el.initialDownloadCards.classList.toggle("hidden", turn.generated_downloads.length === 0);
        el.secIntuition.innerHTML = "";
        el.secMath.innerHTML = "";
        el.secHfss.innerHTML = "";
        el.secCues.innerHTML = "";
      } else {
        state.chatHistory.push({ role: "user", text: query, is_initial_concept: false });
        state.chatHistory.push(turn);
        renderFollowupTurns(state.chatHistory);
      }

      renderSkillResult(payload);
      if (state.activeProjectId) fetchProjects();
      showToast("Pro Skill ready in right Canvas.", "success");
    } catch (err) {
      stopProgressIndicator();
      el.followupTurns.querySelectorAll(".pending-user-turn").forEach((n) => n.remove());
      showError(err.message || "Pro Skill execution failed.");
    }
  }

  // ---------------------------------------------------------------------------
  // Workspace 1: RF & HFSS Projects
  // ---------------------------------------------------------------------------
  function getActiveProjectObj() {
    if (!state.activeProjectId) return null;
    return state.projects.find((p) => p.id === state.activeProjectId) || null;
  }

  function renderActiveProjectIndicators() {
    const active = getActiveProjectObj();

    if (el.activeProjectChip) {
      if (active) {
        el.activeProjectChip.innerHTML = `Project: ${escapeHtml(active.name)} <button type="button" id="clearActiveProjectChipBtn" style="border:none;background:transparent;color:inherit;cursor:pointer;font-weight:700;padding:0 0 0 4px;" aria-label="Clear active project">&times;</button>`;
        el.activeProjectChip.classList.remove("hidden");
        const clearBtn = document.getElementById("clearActiveProjectChipBtn");
        if (clearBtn) {
          clearBtn.addEventListener("click", () => {
            setActiveProject("");
          });
        }
      } else {
        el.activeProjectChip.classList.add("hidden");
        el.activeProjectChip.innerHTML = "";
      }
    }

    if (el.activeProjectBanner) {
      if (active) {
        el.activeProjectBanner.innerHTML = `
          <div>
            <strong>Active Chat Context:</strong> ${escapeHtml(active.name)}
            <span class="ws-badge ws-badge-gold" style="margin-left:6px;">${escapeHtml(active.target_band)}</span>
            <span class="ws-badge" style="margin-left:4px;">${escapeHtml(active.substrate)}</span>
          </div>
          <div class="ws-actions">
            <button type="button" class="mini-btn" id="bannerGoChatBtn">Open Studio Chat</button>
            <button type="button" class="mini-btn" id="bannerClearProjectBtn">Clear Context</button>
          </div>
        `;
        const goBtn = document.getElementById("bannerGoChatBtn");
        const clrBtn = document.getElementById("bannerClearProjectBtn");
        if (goBtn) goBtn.addEventListener("click", () => switchWorkspace("chat"));
        if (clrBtn) clrBtn.addEventListener("click", () => setActiveProject(""));
      } else {
        el.activeProjectBanner.innerHTML =
          "<span><strong>Active Chat Context:</strong> None selected &mdash; click <strong>Use in Chat</strong> on any project to inject its substrate, band &amp; custom RF instructions into Gemini / ChatGPT.</span>";
      }
    }
  }

  function setActiveProject(projectId) {
    persistActiveProjectId(projectId);
    renderActiveProjectIndicators();
    renderProjectsWorkspace();
    const active = getActiveProjectObj();
    if (active) {
      showToast(`Active project set to "${active.name}" for Studio Chat.`, "success");
    } else {
      showToast("Cleared active project context.", "info");
    }
  }

  function openProjectModal(data, isEdit) {
    const src = data || {};
    el.projectModalTitle.textContent = isEdit ? "Edit RF Project" : "New RF Project";
    el.projectIdInput.value = isEdit && src.id ? src.id : "";
    el.projectNameInput.value = src.name || "";
    el.projectDescInput.value = src.description || "";
    el.projectSubstrateInput.value = src.substrate || "Rogers RO4350B";
    el.projectBandInput.value = src.target_band || "3.5 GHz (5G n78)";
    el.projectSolverInput.value = src.solver || "Ansys HFSS";
    el.projectInstructionsInput.value = src.instructions || "";
    el.projectModal.classList.remove("hidden");
    el.projectNameInput.focus();
  }

  function closeProjectModal() {
    el.projectModal.classList.add("hidden");
  }

  function renderProjectDetailDrawer(project) {
    if (!el.projectDetailDrawer) return;
    if (!project) {
      el.projectDetailDrawer.classList.add("hidden");
      el.projectDetailDrawer.innerHTML = "";
      return;
    }

    const threads = Array.isArray(project.threads) ? project.threads : [];
    const scans = Array.isArray(project.scans) ? project.scans : [];
    const scripts = Array.isArray(project.scripts) ? project.scripts : [];

    const threadsHtml = threads.length
      ? threads
          .map(
            (t) => `
            <div class="project-linked-item">
              <div>
                <strong>${escapeHtml(t.title || t.slug || "Study Thread")}</strong>
                <span class="ws-badge" style="margin-left:6px;">${escapeHtml(t.slug || t.id || "")}</span>
              </div>
              <button type="button" class="mini-btn" data-open-thread="${escapeHtml(t.slug || "")}">Open in Chat &rarr;</button>
            </div>`
          )
          .join("")
      : '<div class="ws-card-desc">No chat threads linked yet. Activate this project and start a Studio Chat conversation.</div>';

    const scansHtml = scans.length
      ? scans
          .map(
            (s) => `
            <div class="project-linked-item">
              <div>
                <strong>${escapeHtml(s.filename || s.analysis_id || "Touchstone Scan")}</strong>
                <span class="ws-badge ws-badge-gold" style="margin-left:6px;">${escapeHtml(s.n_ports || 1)}-Port</span>
                ${
                  typeof s.f0_ghz === "number"
                    ? `<span class="ws-badge" style="margin-left:4px;">f0=${Number(s.f0_ghz).toFixed(3)} GHz</span>`
                    : ""
                }
                ${
                  typeof s.min_s11_db === "number"
                    ? `<span class="ws-badge" style="margin-left:4px;">|S11|=${Number(s.min_s11_db).toFixed(1)} dB</span>`
                    : ""
                }
              </div>
              <span class="ws-card-meta"><code>${escapeHtml(s.analysis_id || s.id || "")}</code></span>
            </div>`
          )
          .join("")
      : '<div class="ws-card-desc">No Touchstone .s1p/.s2p/.s4p scans linked yet.</div>';

    const scriptsHtml = scripts.length
      ? scripts
          .map((sc) => {
            const runId = sc.run_id || sc.id || "";
            const dlUrl = sc.download_url || (runId ? `/api/skills/download/${encodeURIComponent(runId)}` : "");
            const fname = sc.artifact_filename || sc.filename || "rf_script.py";
            return `
              <div class="project-linked-item">
                <div>
                  <strong>${escapeHtml(sc.title || fname)}</strong>
                  <span class="ws-badge" style="margin-left:6px;"><code>${escapeHtml(fname)}</code></span>
                </div>
                ${
                  dlUrl
                    ? `<button type="button" class="mini-btn" data-download-script="${escapeHtml(dlUrl)}" data-script-name="${escapeHtml(fname)}">Download .py</button>`
                    : ""
                }
              </div>`;
          })
          .join("")
      : '<div class="ws-card-desc">No PyAEDT or post-processing scripts linked yet.</div>';

    el.projectDetailDrawer.innerHTML = `
      <div class="ws-card-head">
        <div>
          <h3>${escapeHtml(project.name)}</h3>
          <p class="ws-card-desc">${escapeHtml(project.description || "RF engineering workspace project.")}</p>
        </div>
        <div class="ws-actions">
          <button type="button" class="canvas-chip primary-chip" id="drawerUseProjectBtn">Use in Chat</button>
          <button type="button" class="mini-btn" id="drawerEditProjectBtn">Edit Spec</button>
          <button type="button" class="mini-btn" id="drawerZipProjectBtn">Export ZIP</button>
          <button type="button" class="mini-btn" id="drawerCloseProjectBtn">Close</button>
        </div>
      </div>

      <div class="project-spec-grid">
        <div class="kpi-tile"><div class="kpi-label">Substrate</div><div class="kpi-val" style="font-size:0.86rem;">${escapeHtml(project.substrate)}</div></div>
        <div class="kpi-tile"><div class="kpi-label">Target Band</div><div class="kpi-val" style="font-size:0.86rem;">${escapeHtml(project.target_band)}</div></div>
        <div class="kpi-tile"><div class="kpi-label">EM Solver</div><div class="kpi-val" style="font-size:0.86rem;">${escapeHtml(project.solver)}</div></div>
        <div class="kpi-tile"><div class="kpi-label">Project ID</div><div class="kpi-val" style="font-size:0.86rem;">${escapeHtml(project.id)}</div></div>
      </div>

      <div class="card-block">
        <h4>Custom RF Engineering Instructions</h4>
        <p class="prose">${escapeHtml(project.instructions || "No custom RF instructions specified.")}</p>
      </div>

      <div class="card-block">
        <h4>Linked Study Threads (${threads.length})</h4>
        <div class="project-linked-list">${threadsHtml}</div>
      </div>

      <div class="card-block">
        <h4>Linked Touchstone .s1p / .s2p / .s4p Scans (${scans.length})</h4>
        <div class="project-linked-list">${scansHtml}</div>
      </div>

      <div class="card-block">
        <h4>Linked PyAEDT &amp; Python Scripts (${scripts.length})</h4>
        <div class="project-linked-list">${scriptsHtml}</div>
      </div>
    `;
    el.projectDetailDrawer.classList.remove("hidden");

    const useBtn = document.getElementById("drawerUseProjectBtn");
    const editBtn = document.getElementById("drawerEditProjectBtn");
    const zipBtn = document.getElementById("drawerZipProjectBtn");
    const closeBtn = document.getElementById("drawerCloseProjectBtn");

    if (useBtn) useBtn.addEventListener("click", () => {
      setActiveProject(project.id);
      switchWorkspace("chat");
    });
    if (editBtn) editBtn.addEventListener("click", () => openProjectModal(project, true));
    if (zipBtn) zipBtn.addEventListener("click", () => exportProjectZip(project.id, project.name));
    if (closeBtn) closeBtn.addEventListener("click", () => {
      state.inspectedProjectId = "";
      renderProjectDetailDrawer(null);
    });

    el.projectDetailDrawer.querySelectorAll("[data-open-thread]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const slug = btn.getAttribute("data-open-thread");
        if (slug) {
          switchWorkspace("chat");
          loadSavedTopic(slug);
        }
      });
    });

    el.projectDetailDrawer.querySelectorAll("[data-download-script]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const url = btn.getAttribute("data-download-script");
        const fname = btn.getAttribute("data-script-name") || "script.py";
        if (url) triggerBrowserDownload(url, fname);
      });
    });
  }

  function exportProjectZip(projectId, projectName) {
    const safeName = (projectName || projectId || "rf_project").toLowerCase().replace(/[^a-z0-9]+/g, "_");
    triggerBrowserDownload(`/api/projects/${encodeURIComponent(projectId)}/export-zip`, `${safeName}.zip`);
    showToast(`Downloading ${safeName}.zip bundle...`, "success");
  }

  function renderProjectsWorkspace() {
    if (el.navProjectsCount) {
      el.navProjectsCount.textContent = String(state.projects.length);
    }
    if (el.projectsBackendBadge) {
      const isCloud = state.projectStorageBackend === "supabase";
      el.projectsBackendBadge.textContent = isCloud ? "Supabase Cloud" : "Local Store";
      el.projectsBackendBadge.className = `ws-badge ${isCloud ? "ws-badge-ok" : "ws-badge-muted"}`;
    }

    renderActiveProjectIndicators();

    if (el.projectTemplatesRow) {
      const templates = state.projectTemplates.length ? state.projectTemplates : DEFAULT_PROJECT_TEMPLATES;
      el.projectTemplatesRow.innerHTML =
        '<span class="ws-badge ws-badge-gold">Starter Templates</span>' +
        templates
          .map(
            (tpl) =>
              `<button type="button" class="sample-chip" data-project-template="${escapeHtml(tpl.id)}">+ ${escapeHtml(tpl.name)}</button>`
          )
          .join("");
      el.projectTemplatesRow.querySelectorAll("[data-project-template]").forEach((btn) => {
        btn.addEventListener("click", () => {
          const tid = btn.getAttribute("data-project-template");
          const tpl = templates.find((t) => t.id === tid);
          if (tpl) openProjectModal(tpl, false);
        });
      });
    }

    if (!el.projectsGrid) return;
    if (state.projects.length === 0) {
      el.projectsGrid.innerHTML = `
        <div class="ws-empty" style="grid-column:1/-1;">
          <strong>No RF projects created yet.</strong><br>
          Pick a starter template above (<em>5G MIMO 3.5 GHz</em>, <em>X-Band Waveguide</em>, or <em>HFSS PyAEDT Automation</em>) or click <strong>+ New Project</strong> to begin.
        </div>`;
      renderProjectDetailDrawer(null);
      return;
    }

    el.projectsGrid.innerHTML = "";
    state.projects.forEach((proj) => {
      const isActive = proj.id === state.activeProjectId;
      const tCount = (proj.threads || []).length;
      const sCount = (proj.scans || []).length;
      const pCount = (proj.scripts || []).length;

      const card = document.createElement("article");
      card.className = `ws-card ${isActive ? "active" : ""}`;
      card.innerHTML = `
        <div style="display:flex;flex-direction:column;gap:10px;">
          <div class="ws-card-head">
            <h3>${escapeHtml(proj.name)}</h3>
            ${isActive ? '<span class="ws-badge ws-badge-gold">Active in Chat</span>' : ""}
          </div>
          <p class="ws-card-desc">${escapeHtml(proj.description || "RF & HFSS workspace project.")}</p>
          <div class="ws-card-meta">
            <span class="ws-badge ws-badge-gold">${escapeHtml(proj.substrate)}</span>
            <span class="ws-badge">${escapeHtml(proj.target_band)}</span>
            <span class="ws-badge">${escapeHtml(proj.solver)}</span>
          </div>
          <div class="ws-card-meta">
            <span>${tCount} Thread${tCount === 1 ? "" : "s"}</span>
            <span>&middot;</span>
            <span>${sCount} Scan${sCount === 1 ? "" : "s"}</span>
            <span>&middot;</span>
            <span>${pCount} Script${pCount === 1 ? "" : "s"}</span>
          </div>
        </div>
        <div class="ws-card-actions">
          <div style="display:flex;flex-wrap:wrap;gap:6px;">
            <button type="button" class="canvas-chip ${isActive ? "" : "primary-chip"}" data-proj-use="${escapeHtml(proj.id)}">
              ${isActive ? "Active" : "Use in Chat"}
            </button>
            <button type="button" class="mini-btn" data-proj-inspect="${escapeHtml(proj.id)}">Inspect / Edit</button>
            <button type="button" class="mini-btn" data-proj-zip="${escapeHtml(proj.id)}">Export ZIP</button>
          </div>
          <button type="button" class="mini-btn" data-proj-del="${escapeHtml(proj.id)}" style="color:var(--danger);">Delete</button>
        </div>
      `;

      card.querySelector("[data-proj-use]").addEventListener("click", () => {
        setActiveProject(proj.id);
      });
      card.querySelector("[data-proj-inspect]").addEventListener("click", () => {
        inspectProjectById(proj.id);
      });
      card.querySelector("[data-proj-zip]").addEventListener("click", () => {
        exportProjectZip(proj.id, proj.name);
      });
      card.querySelector("[data-proj-del]").addEventListener("click", () => {
        deleteProjectById(proj.id, proj.name);
      });
      el.projectsGrid.appendChild(card);
    });

    if (state.inspectedProjectId) {
      const found = state.projects.find((p) => p.id === state.inspectedProjectId);
      renderProjectDetailDrawer(found || null);
    }
  }

  async function inspectProjectById(projectId) {
    state.inspectedProjectId = projectId;
    try {
      const resp = await apiFetch(`/api/projects/${encodeURIComponent(projectId)}`);
      if (resp.ok) {
        const fresh = await resp.json();
        renderProjectDetailDrawer(fresh);
        if (el.projectDetailDrawer) {
          el.projectDetailDrawer.scrollIntoView({ behavior: "smooth", block: "nearest" });
        }
        return;
      }
    } catch (_err) {
      // Fallback to cached project
    }
    const local = state.projects.find((p) => p.id === projectId);
    renderProjectDetailDrawer(local || null);
  }

  async function deleteProjectById(projectId, projectName) {
    if (!window.confirm(`Delete project "${projectName || projectId}"?`)) return;
    try {
      const resp = await apiFetch(`/api/projects/${encodeURIComponent(projectId)}`, {
        method: "DELETE",
      });
      const data = await resp.json().catch(() => ({}));
      if (!resp.ok) throw new Error(data.detail || "Failed to delete project");
      if (state.activeProjectId === projectId) persistActiveProjectId("");
      if (state.inspectedProjectId === projectId) state.inspectedProjectId = "";
      await fetchProjects();
      showToast(`Deleted project "${projectName}".`, "info");
    } catch (err) {
      showToast(err.message || "Could not delete project.", "error");
    }
  }

  async function fetchProjects() {
    try {
      const resp = await apiFetch("/api/projects");
      if (!resp.ok) return;
      const data = await resp.json();
      state.projects = Array.isArray(data.projects) ? data.projects : [];
      if (Array.isArray(data.templates) && data.templates.length > 0) {
        state.projectTemplates = data.templates;
      }
      state.projectStorageBackend = data.storage_backend || "local";

      if (state.activeProjectId && !state.projects.some((p) => p.id === state.activeProjectId)) {
        persistActiveProjectId("");
      }
      renderProjectsWorkspace();
      if (state.activeWorkspace === "plugins") {
        renderPluginsWorkspace();
      }
    } catch (_err) {
      renderProjectsWorkspace();
    }
  }

  // ---------------------------------------------------------------------------
  // Workspace 2: Skills Hub (Built-In + Custom Skills)
  // ---------------------------------------------------------------------------
  function openSkillBuilderModal(skill) {
    const isEdit = Boolean(skill && skill.id);
    el.skillBuilderTitle.textContent = isEdit ? "Edit Custom RF Skill" : "Create Custom RF Skill";
    el.skillEditIdInput.value = isEdit ? skill.id : "";
    el.skillNameInput.value = (skill && skill.name) || "";
    el.skillDescInput.value = (skill && skill.description) || "";
    el.skillKeywordsInput.value = Array.isArray(skill && skill.trigger_keywords)
      ? skill.trigger_keywords.join(", ")
      : (skill && skill.trigger_keywords) || "";
    el.skillInstructionsInput.value = (skill && skill.system_instructions) || "";
    el.skillEnabledInput.checked = skill ? skill.enabled !== false : true;
    el.skillBuilderModal.classList.remove("hidden");
    el.skillNameInput.focus();
  }

  function closeSkillBuilderModal() {
    el.skillBuilderModal.classList.add("hidden");
  }

  function setAiModeUi(mode) {
    state.aiMode = mode;
    document.querySelectorAll(".mode-pill").forEach((p) => {
      p.classList.toggle("active", p.getAttribute("data-mode") === mode);
    });
    if (mode === "pro_skills") {
      el.promptInput.placeholder = "Describe PyAEDT HFSS geometry (e.g. '2.4 GHz patch on Rogers 5880') or RF trade-off...";
    } else if (mode === "deep_research") {
      el.promptInput.placeholder = "Ask an RF engineering question for Deep Research + web citations...";
    } else {
      el.promptInput.placeholder = "Ask any RF concept, attach .s1p/.s2p/.s4p, or switch to Pro Skills...";
    }
  }

  function runSkillInStudio(skill) {
    const activeProj = getActiveProjectObj();
    let prompt = SKILL_DEFAULT_PROMPTS[skill.id];
    if (!prompt) {
      prompt = skill.description
        ? `Run "${skill.name}": ${skill.description}`
        : `Execute custom RF engineering skill "${skill.name}"`;
    }
    if (activeProj) {
      prompt += ` (Project: ${activeProj.name}, ${activeProj.substrate}, ${activeProj.target_band})`;
    }
    setAiModeUi("pro_skills");
    switchWorkspace("chat");
    submitProSkill(prompt, skill.id);
  }

  async function toggleSkillEnabled(skillId, enabled) {
    try {
      const resp = await apiFetch(`/api/skills/${encodeURIComponent(skillId)}/toggle`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ enabled: Boolean(enabled) }),
      });
      const data = await resp.json().catch(() => ({}));
      if (!resp.ok) throw new Error(data.detail || "Could not toggle skill");
      await fetchSkills();
      showToast(`Skill ${enabled ? "enabled" : "disabled"}.`, "info");
    } catch (err) {
      showToast(err.message || "Failed to update skill toggle.", "error");
    }
  }

  async function deleteCustomSkillById(skillId, skillName) {
    if (!window.confirm(`Delete custom skill "${skillName || skillId}"?`)) return;
    try {
      const resp = await apiFetch(`/api/skills/custom/${encodeURIComponent(skillId)}`, {
        method: "DELETE",
      });
      const data = await resp.json().catch(() => ({}));
      if (!resp.ok) throw new Error(data.detail || "Failed to delete skill");
      await fetchSkills();
      showToast(`Deleted custom skill "${skillName}".`, "info");
    } catch (err) {
      showToast(err.message || "Could not delete custom skill.", "error");
    }
  }

  function renderSkillsWorkspace() {
    const builtins = Array.isArray(state.skillsData.skills) ? state.skillsData.skills : [];
    const customs = Array.isArray(state.skillsData.custom_skills) ? state.skillsData.custom_skills : [];
    const smTotal = Number(state.superModelsData.total || 32);

    if (el.navSkillsCount) el.navSkillsCount.textContent = String(smTotal);
    if (el.builtinSkillsCount) el.builtinSkillsCount.textContent = String(builtins.length);
    if (el.customSkillsCount) el.customSkillsCount.textContent = String(customs.length);
    if (el.skillsTierBadge) {
      const unlocked = Boolean(state.superModelsData.unlocked || state.skillsData.unlocked || state.activeTier === "pro");
      el.skillsTierBadge.textContent = unlocked ? `${smTotal} Super Models Unlocked` : `${smTotal} Pro Super Models`;
      el.skillsTierBadge.className = `ws-badge ${unlocked ? "ws-badge-gold" : "ws-badge-muted"}`;
    }
    renderSuperModelsSection();

    if (el.builtinSkillsGrid) {
      el.builtinSkillsGrid.innerHTML = "";
      builtins.forEach((sk) => {
        const isEnabled = sk.enabled !== false;
        const card = document.createElement("article");
        card.className = `skill-card ${isEnabled ? "enabled" : "disabled"}`;
        card.innerHTML = `
          <div style="display:flex;flex-direction:column;gap:10px;">
            <div class="ws-card-head">
              <div>
                <h4>${escapeHtml(sk.name)}</h4>
                <div class="ws-card-meta" style="margin-top:4px;">
                  <span class="ws-badge ws-badge-gold">${escapeHtml(formatDomain(sk.category || "rf_skill"))}</span>
                  <span class="ws-badge">${escapeHtml(sk.downloadable_ext || ".py")}</span>
                </div>
              </div>
              <label class="skill-toggle-switch" title="Enable or disable ${escapeHtml(sk.name)}">
                <input type="checkbox" ${isEnabled ? "checked" : ""} aria-label="Toggle ${escapeHtml(sk.name)}">
                <span></span>
              </label>
            </div>
            <p class="ws-card-desc">${escapeHtml(sk.description || "")}</p>
          </div>
          <div class="ws-card-actions">
            <span class="ws-card-meta"><code>${escapeHtml(sk.id)}</code></span>
            <button type="button" class="canvas-chip primary-chip" data-run-skill="${escapeHtml(sk.id)}" ${isEnabled ? "" : "disabled"}>
              Run in Studio
            </button>
          </div>
        `;
        const cb = card.querySelector('input[type="checkbox"]');
        cb.addEventListener("change", () => toggleSkillEnabled(sk.id, cb.checked));
        card.querySelector("[data-run-skill]").addEventListener("click", () => runSkillInStudio(sk));
        el.builtinSkillsGrid.appendChild(card);
      });
    }

    if (el.customSkillsGrid) {
      el.customSkillsGrid.innerHTML = "";
      if (customs.length === 0) {
        el.customSkillsGrid.innerHTML = `
          <div class="ws-empty" style="grid-column:1/-1;">
            <strong>No custom skills yet.</strong><br>
            Click <strong>+ Add Skill</strong> above to package your own RF design rules, HFSS boundary checks, or filter synthesis templates.
          </div>`;
        return;
      }

      customs.forEach((sk) => {
        const isEnabled = sk.enabled !== false;
        const kws = Array.isArray(sk.trigger_keywords) ? sk.trigger_keywords : [];
        const kwHtml = kws.map((k) => `<span class="skill-kw-chip">#${escapeHtml(k)}</span>`).join("");

        const card = document.createElement("article");
        card.className = `skill-card ${isEnabled ? "enabled" : "disabled"}`;
        card.innerHTML = `
          <div style="display:flex;flex-direction:column;gap:10px;">
            <div class="ws-card-head">
              <div>
                <h4>${escapeHtml(sk.name)}</h4>
                <div class="ws-card-meta" style="margin-top:4px;">
                  <span class="ws-badge ws-badge-ok">Custom Skill</span>
                </div>
              </div>
              <label class="skill-toggle-switch" title="Enable or disable ${escapeHtml(sk.name)}">
                <input type="checkbox" ${isEnabled ? "checked" : ""} aria-label="Toggle ${escapeHtml(sk.name)}">
                <span></span>
              </label>
            </div>
            <p class="ws-card-desc">${escapeHtml(sk.description || "Custom RF engineering instructions.")}</p>
            ${kwHtml ? `<div class="skill-keywords">${kwHtml}</div>` : ""}
          </div>
          <div class="ws-card-actions">
            <div style="display:flex;gap:6px;flex-wrap:wrap;">
              <button type="button" class="canvas-chip primary-chip" data-run-custom="${escapeHtml(sk.id)}" ${isEnabled ? "" : "disabled"}>Run</button>
              <button type="button" class="mini-btn" data-edit-custom="${escapeHtml(sk.id)}">Edit</button>
            </div>
            <button type="button" class="mini-btn" data-del-custom="${escapeHtml(sk.id)}" style="color:var(--danger);">Delete</button>
          </div>
        `;
        const cb = card.querySelector('input[type="checkbox"]');
        cb.addEventListener("change", () => toggleSkillEnabled(sk.id, cb.checked));
        card.querySelector("[data-run-custom]").addEventListener("click", () => runSkillInStudio(sk));
        card.querySelector("[data-edit-custom]").addEventListener("click", () => openSkillBuilderModal(sk));
        card.querySelector("[data-del-custom]").addEventListener("click", () => deleteCustomSkillById(sk.id, sk.name));
        el.customSkillsGrid.appendChild(card);
      });
    }
  }

  function renderSuperModelsSection() {
    const allModels = Array.isArray(state.superModelsData.models) ? state.superModelsData.models : [];
    const unlocked = Boolean(state.superModelsData.unlocked || state.activeTier === "pro");
    const cat = state.superModelCategory || "all";
    const q = (state.superModelSearch || "").trim().toLowerCase();

    if (el.superModelsFreeBanner) {
      el.superModelsFreeBanner.classList.toggle("hidden", unlocked);
    }

    const filtered = allModels.filter((m) => {
      if (cat !== "all" && m.category !== cat) return false;
      if (q) {
        const hay = [
          String(m.number || ""),
          m.id || "",
          m.name || "",
          m.category_label || "",
          m.tagline || "",
          m.what_it_automates || "",
          Array.isArray(m.output_types) ? m.output_types.join(" ") : "",
        ]
          .join(" ")
          .toLowerCase();
        if (!hay.includes(q)) return false;
      }
      return true;
    });

    if (el.superModelsCount) {
      el.superModelsCount.textContent =
        filtered.length === allModels.length
          ? `${allModels.length || 32}`
          : `${filtered.length} / ${allModels.length || 32}`;
    }

    if (el.superModelsCategoryBar) {
      el.superModelsCategoryBar.querySelectorAll("[data-sm-cat]").forEach((btn) => {
        const active = (btn.getAttribute("data-sm-cat") || "all") === cat;
        btn.classList.toggle("active", active);
        btn.setAttribute("aria-selected", active ? "true" : "false");
      });
    }

    if (!el.superModelsGrid) return;
    el.superModelsGrid.innerHTML = "";

    if (filtered.length === 0) {
      el.superModelsGrid.innerHTML = `
        <div class="ws-empty" style="grid-column:1/-1;">
          <strong>No matching Super Models found.</strong><br>
          Try clearing your search or switching back to <strong>All (32)</strong>.
        </div>`;
      return;
    }

    filtered.forEach((m) => {
      const numStr = String(m.number || 0).padStart(2, "0");
      const deliverables = (Array.isArray(m.output_types) ? m.output_types : [])
        .map((d) => `<span class="sm-deliv-pill">${escapeHtml(d)}</span>`)
        .join("");

      const card = document.createElement("article");
      card.className = "sm-card";
      card.innerHTML = `
        <div class="sm-card-top">
          <div class="sm-card-badges">
            <div class="sm-card-badges-left">
              <span class="sm-num-badge">#${escapeHtml(numStr)}</span>
              <span class="ws-badge">${escapeHtml(m.category_label || m.category)}</span>
            </div>
            <span class="ws-badge ${unlocked ? "ws-badge-ok" : "ws-badge-gold"}">${unlocked ? "PRO ACTIVE" : "PRO"}</span>
          </div>
          <h4 class="sm-title">${escapeHtml(m.name)}</h4>
          <p class="sm-tagline">${escapeHtml(m.tagline || "")}</p>
          <div class="sm-automates-box">
            <span class="sm-automates-label">What It Automates</span>
            <span>${escapeHtml(m.what_it_automates || "")}</span>
          </div>
          <div class="sm-meta-strip">
            <span class="sm-time-badge">${escapeHtml(m.time_saved || "Saves hours")}</span>
            <div class="sm-deliverables">${deliverables}</div>
          </div>
          <details class="sm-sample-details">
            <summary>Inspect sample prompt</summary>
            <div class="sm-sample-text">${escapeHtml(m.sample_prompt || "")}</div>
          </details>
        </div>
        <div class="ws-card-actions">
          <span class="ws-card-meta"><code>${escapeHtml(m.id)}</code></span>
          <div style="display:flex;gap:6px;flex-wrap:wrap;">
            <button type="button" class="mini-btn" data-preview-sm="${escapeHtml(m.id)}">Preview Sample</button>
            <button type="button" class="canvas-chip primary-chip" data-launch-sm="${escapeHtml(m.id)}">
              ${unlocked ? "Launch Super Model" : "Launch (Pro)"}
            </button>
          </div>
        </div>
      `;

      const previewBtn = card.querySelector("[data-preview-sm]");
      if (previewBtn) {
        previewBtn.addEventListener("click", () => openSuperModelPreview(m));
      }
      const launchBtn = card.querySelector("[data-launch-sm]");
      if (launchBtn) {
        launchBtn.addEventListener("click", () => launchSuperModel(m));
      }
      el.superModelsGrid.appendChild(card);
    });
  }

  let activePreviewModelObj = null;

  function closeSuperModelPreviewModal() {
    if (el.superModelPreviewModal) {
      el.superModelPreviewModal.classList.add("hidden");
    }
    activePreviewModelObj = null;
  }

  async function openSuperModelPreview(modelObj) {
    if (!modelObj || !el.superModelPreviewModal) return;
    activePreviewModelObj = modelObj;
    if (el.smPreviewTitle) el.smPreviewTitle.textContent = `${modelObj.name} — Sample Preview`;
    if (el.smPreviewSubtitle) {
      el.smPreviewSubtitle.textContent = `${modelObj.category_label || "RF Super Model"} · ${modelObj.time_saved || ""}`;
    }
    if (el.smPreviewCode) el.smPreviewCode.textContent = "Loading verified sample calculations & script...";
    if (el.smPreviewCalcs) {
      el.smPreviewCalcs.innerHTML = "";
      el.smPreviewCalcs.classList.add("hidden");
    }
    el.superModelPreviewModal.classList.remove("hidden");

    try {
      const resp = await apiFetch(`/api/super-models/${encodeURIComponent(modelObj.id)}/preview`);
      const data = await resp.json().catch(() => ({}));
      if (!resp.ok) throw new Error(data.detail || `Preview failed (${resp.status})`);
      if (el.smPreviewNote && data.honest_note) {
        el.smPreviewNote.textContent = data.honest_note;
      }
      if (el.smPreviewFilename) {
        el.smPreviewFilename.textContent = data.artifact_filename || `${modelObj.id}.py`;
      }
      if (el.smPreviewCalcs && data.verified_calculations && data.verified_calculations.outputs) {
        el.smPreviewCalcs.innerHTML = renderVerifiedCalculationsHtml(data.verified_calculations);
        el.smPreviewCalcs.classList.remove("hidden");
      }
      if (el.smPreviewCode) {
        el.smPreviewCode.textContent = data.sample_code || data.sample_markdown || "";
      }
      const unlocked = Boolean(data.unlocked || state.activeTier === "pro");
      if (el.smPreviewLaunchBtn) {
        el.smPreviewLaunchBtn.textContent = unlocked ? "Launch Super Model" : "Unlock Pro to Launch";
      }
    } catch (err) {
      if (el.smPreviewCode) el.smPreviewCode.textContent = `Could not load preview: ${err.message}`;
    }
  }

  async function fetchSuperModels() {
    try {
      const resp = await apiFetch("/api/super-models");
      if (!resp.ok) return;
      const data = await resp.json();
      state.superModelsData = {
        total: Number(data.total || (data.models ? data.models.length : 32)),
        categories: Array.isArray(data.categories) ? data.categories : [],
        models: Array.isArray(data.models) ? data.models : [],
        unlocked: Boolean(data.unlocked),
      };
      if (el.navSkillsCount) el.navSkillsCount.textContent = String(state.superModelsData.total || 32);
      renderSuperModelsSection();
    } catch (_err) {
      renderSuperModelsSection();
    }
  }

  async function launchSuperModel(modelObj) {
    if (!modelObj) return;
    const unlocked = Boolean(state.superModelsData.unlocked || state.activeTier === "pro");
    if (!unlocked) {
      openPlansModal(
        `"${modelObj.name}" is part of the 32+ Pro RF Super Models suite (${modelObj.time_saved}). Pay ₹299 / 3 months (or ₹49 for Verified Students) via UPI for instant 24h provisional unlock!`
      );
      return;
    }

    let prompt = modelObj.sample_prompt || `Run ${modelObj.name}`;
    const activeProj = getActiveProjectObj();
    if (activeProj) {
      prompt += ` (Project: ${activeProj.name}, ${activeProj.substrate}, ${activeProj.target_band})`;
    }

    if (state.activeWorkspace !== "chat") {
      switchWorkspace("chat");
    }
    const isFollowup = Boolean(state.activeSlug);
    if (isFollowup) {
      const pendingWrap = document.createElement("div");
      pendingWrap.className = "user-turn pending-user-turn";
      pendingWrap.innerHTML = `<div class="user-bubble">${escapeHtml(prompt)}</div>`;
      el.followupTurns.appendChild(pendingWrap);
    } else {
      setUserBubbleContent(el.userPromptBubble, prompt, []);
    }
    startProgressIndicator(modelObj.name, isFollowup, []);

    try {
      const resp = await apiFetch(`/api/super-models/${encodeURIComponent(modelObj.id)}/run`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          query: prompt,
          project_id: state.activeProjectId || null,
          provider: state.aiProvider,
          model: state.aiModel,
        }),
      });
      const payload = await resp.json().catch(() => ({}));
      if (resp.status === 402 && payload.upgrade_required) {
        stopProgressIndicator();
        el.followupTurns.querySelectorAll(".pending-user-turn").forEach((n) => n.remove());
        openPlansModal(payload.detail);
        return;
      }
      if (!resp.ok) throw new Error(payload.detail || `Super Model failed (${resp.status})`);

      stopProgressIndicator();
      el.followupTurns.querySelectorAll(".pending-user-turn").forEach((n) => n.remove());
      surfaceAiErrorIfAny(payload);

      const turn = {
        role: "assistant",
        text: payload.markdown || `Generated **${payload.title}** in the Pro Skill / PyAEDT Canvas.`,
        thinking_summary: payload.thinking_summary || "",
        ai_mode: "pro_skill",
        model: payload.skill_id || modelObj.id,
        citations: payload.citations || [],
        generated_downloads: payload.download_url
          ? [
              {
                label: payload.artifact_filename || "Script",
                filename: payload.artifact_filename,
                download_url: payload.download_url,
                size_bytes: (payload.artifact_content || "").length,
              },
            ]
          : [],
      };

      if (!isFollowup) {
        el.assistantTurn.classList.remove("hidden");
        el.responseTitle.textContent = payload.title || modelObj.name;
        el.responseMeta.innerHTML = `<span class="meta-pill">${escapeHtml(modelObj.category_label || "Super Model")}</span><span class="meta-pill">${escapeHtml(modelObj.time_saved || "")}</span>`;
        el.initialThinkingSlot.innerHTML = renderThinkingDrawerHtml(turn.thinking_summary, turn.ai_mode, turn.model);
        wireThinkingDrawerLabels(el.initialThinkingSlot);
        el.initialDeepMarkdown.innerHTML = renderMarkdownToHtml(turn.text);
        el.initialDeepMarkdown.classList.remove("hidden");
        const citesHtml = renderCitationsHtml(turn.citations);
        el.initialCitationsSlot.innerHTML = citesHtml;
        el.initialCitationsSlot.classList.toggle("hidden", !citesHtml);
        el.initialDownloadCards.innerHTML = renderDownloadCardsHtml(turn.generated_downloads);
        el.initialDownloadCards.classList.toggle("hidden", turn.generated_downloads.length === 0);
        el.secIntuition.innerHTML = "";
        el.secMath.innerHTML = "";
        el.secHfss.innerHTML = "";
        el.secCues.innerHTML = "";
      } else {
        state.chatHistory.push({ role: "user", text: prompt, is_initial_concept: false });
        state.chatHistory.push(turn);
        renderFollowupTurns(state.chatHistory);
      }

      renderSkillResult(payload);
      if (state.activeProjectId) fetchProjects();
      showToast(`Super Model #${modelObj.number} ready in right Canvas.`, "success");
    } catch (err) {
      stopProgressIndicator();
      el.followupTurns.querySelectorAll(".pending-user-turn").forEach((n) => n.remove());
      showError(err.message || "Super Model execution failed.");
    }
  }

  async function fetchSkills() {
    try {
      const resp = await apiFetch("/api/skills");
      if (!resp.ok) return;
      const data = await resp.json();
      state.skillsData = {
        skills: Array.isArray(data.skills) ? data.skills : [],
        custom_skills: Array.isArray(data.custom_skills) ? data.custom_skills : [],
        toggles: data.toggles || {},
        unlocked: Boolean(data.unlocked),
      };
      renderSkillsWorkspace();
    } catch (_err) {
      renderSkillsWorkspace();
    }
  }

  // ---------------------------------------------------------------------------
  // Workspace 3: Plugins & Connectors
  // ---------------------------------------------------------------------------
  async function updatePluginState(pluginId, bodyObj, successMsg) {
    try {
      const resp = await apiFetch(`/api/plugins/${encodeURIComponent(pluginId)}`, {
        method: "PUT",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(bodyObj),
      });
      const data = await resp.json().catch(() => ({}));
      if (!resp.ok) throw new Error(data.detail || "Failed to update plugin");
      await fetchPlugins();
      if (successMsg) showToast(successMsg, "success");
      return data;
    } catch (err) {
      showToast(err.message || "Plugin update failed.", "error");
      return null;
    }
  }

  async function validateWebhookConnector() {
    try {
      const resp = await apiFetch("/api/plugins/custom-webhook/test", { method: "POST" });
      const data = await resp.json().catch(() => ({}));
      if (!resp.ok) throw new Error(data.detail || "Validation failed");
      state.webhookValidation = data;
      renderPluginsWorkspace();
      const isOk = Boolean(
        data.ok !== undefined
          ? data.ok
          : data.ready !== undefined
          ? data.ready
          : data.valid
      );
      const isSyntaxValid = Boolean(data.valid !== undefined ? data.valid : isOk);
      const msg = data.message || (isOk ? "Webhook connected and ready." : isSyntaxValid ? "Webhook URL syntax valid (enable plugin to activate)." : "Webhook configuration invalid.");
      showToast(msg, isOk ? "success" : isSyntaxValid ? "info" : "error");
    } catch (err) {
      showToast(err.message || "Could not validate webhook.", "error");
    }
  }

  function renderPluginDrawerHtml(plugin) {
    const cfg = plugin.config || {};
    if (plugin.id === "hfss_pyaedt_bridge") {
      return `
        <div class="plugin-drawer">
          <div class="plugin-drawer-grid">
            <label class="field-label">
              <span>AEDT Version</span>
              <input type="text" class="field-input" id="plugHfssVer" value="${escapeHtml(cfg.aedt_version || "2024.2")}">
            </label>
            <label class="field-label">
              <span>Solver CPU Cores</span>
              <input type="number" min="1" max="256" class="field-input" id="plugHfssCores" value="${escapeHtml(cfg.num_cores || 4)}">
            </label>
          </div>
          <label class="toggle-chip" style="align-self:flex-start;">
            <input type="checkbox" id="plugHfssHeadless" ${cfg.non_graphical ? "checked" : ""}>
            <span>Run Non-Graphical (Headless)</span>
          </label>
          <div class="plugin-drawer-actions">
            <button type="button" class="mini-btn" id="plugHfssSaveBtn">Save Config</button>
            <button type="button" class="canvas-chip primary-chip" id="plugHfssDownloadBtn">Download Local Runner (.py)</button>
          </div>
        </div>
      `;
    }

    if (plugin.id === "touchstone_vna_importer") {
      const fmts = Array.isArray(cfg.supported_formats) ? cfg.supported_formats : [".s1p", ".s2p", ".s4p"];
      return `
        <div class="plugin-drawer">
          <div class="plugin-drawer-grid">
            <label class="field-label">
              <span>Default Reference Impedance Z<sub>0</sub> (&Omega;)</span>
              <input type="number" min="1" step="0.5" class="field-input" id="plugTouchZ0" value="${escapeHtml(cfg.default_z0_ohm || 50)}">
            </label>
            <div class="field-label">
              <span>Supported Touchstone Formats</span>
              <div class="ws-card-meta" style="padding-top:6px;">
                ${fmts.map((f) => `<span class="ws-badge ws-badge-gold">${escapeHtml(f)}</span>`).join("")}
              </div>
            </div>
          </div>
          <div class="plugin-drawer-actions">
            <button type="button" class="mini-btn" id="plugTouchSaveBtn">Save Z0</button>
            <button type="button" class="canvas-chip primary-chip" id="plugTouchOpenSmithBtn">Open Smith Chart</button>
            <button type="button" class="sample-chip" data-plug-sample="patch">Patch .s1p</button>
            <button type="button" class="sample-chip" data-plug-sample="mimo">MIMO .s2p</button>
            <button type="button" class="sample-chip" data-plug-sample="mimo4">4-Port .s4p</button>
          </div>
        </div>
      `;
    }

    if (plugin.id === "github_oss_exporter") {
      const lic = cfg.default_license || "MIT";
      const licOpts = ["MIT", "Apache-2.0", "BSD-3-Clause", "GPL-3.0"]
        .map((l) => `<option value="${l}" ${lic === l ? "selected" : ""}>${l}</option>`)
        .join("");
      const projOpts = state.projects.length
        ? state.projects
            .map((p) => `<option value="${escapeHtml(p.id)}">${escapeHtml(p.name)}</option>`)
            .join("")
        : '<option value="">Create a project in Projects tab first</option>';
      return `
        <div class="plugin-drawer">
          <div class="plugin-drawer-grid">
            <label class="field-label">
              <span>Default OSS License</span>
              <select id="plugOssLicense" class="field-input">${licOpts}</select>
            </label>
            <label class="field-label">
              <span>Quick Export Project ZIP</span>
              <select id="plugOssProjectSelect" class="field-input">${projOpts}</select>
            </label>
          </div>
          <label class="toggle-chip" style="align-self:flex-start;">
            <input type="checkbox" id="plugOssReadme" ${cfg.include_readme !== false ? "checked" : ""}>
            <span>Include auto-generated README.md</span>
          </label>
          <div class="plugin-drawer-actions">
            <button type="button" class="mini-btn" id="plugOssSaveBtn">Save Config</button>
            <button type="button" class="canvas-chip primary-chip" id="plugOssExportBtn" ${state.projects.length ? "" : "disabled"}>Export ZIP</button>
          </div>
        </div>
      `;
    }

    if (plugin.id === "supabase_cloud_sync") {
      const buckets = Array.isArray(cfg.buckets) ? cfg.buckets : ["rf-artifacts", "student-proofs"];
      const tables = Array.isArray(cfg.tables)
        ? cfg.tables
        : ["payment_requests", "pro_codes", "study_concepts", "projects", "custom_skills"];
      const configured = Boolean(cfg.configured);
      return `
        <div class="plugin-drawer">
          <div class="ws-card-meta">
            <span class="ws-badge ${configured ? "ws-badge-ok" : "ws-badge-muted"}">
              ${configured ? "Supabase Cloud Live" : "Local JSON Fallback (set SUPABASE_URL & SUPABASE_KEY)"}
            </span>
          </div>
          <div class="field-label">
            <span>Storage Buckets</span>
            <div class="ws-card-meta">
              ${buckets.map((b) => `<span class="ws-badge ws-badge-gold">${escapeHtml(b)}</span>`).join("")}
            </div>
          </div>
          <div class="field-label">
            <span>Synced Postgres Tables</span>
            <div class="ws-card-meta">
              ${tables.map((t) => `<span class="skill-kw-chip">${escapeHtml(t)}</span>`).join("")}
            </div>
          </div>
        </div>
      `;
    }

    if (plugin.id === "custom_webhook_mcp") {
      const proto = cfg.protocol === "mcp" ? "mcp" : "rest";
      const valRes = state.webhookValidation;
      let valHtml = "";
      if (valRes) {
        const valOk = Boolean(
          valRes.ok !== undefined
            ? valRes.ok
            : valRes.ready !== undefined
            ? valRes.ready
            : valRes.valid
        );
        const valSyntax = Boolean(valRes.valid !== undefined ? valRes.valid : valOk);
        const valBorder = valOk ? "var(--emerald)" : valSyntax ? "var(--accent-border)" : "var(--danger)";
        const valBg = valOk ? "var(--emerald-soft)" : valSyntax ? "var(--amber-soft)" : "var(--danger-soft)";
        const valColor = valOk ? "var(--emerald)" : valSyntax ? "var(--text)" : "var(--danger)";
        valHtml = `<div class="checkout-status" style="margin:0;padding:8px 11px;font-size:0.78rem;border-color:${valBorder};background:${valBg};color:${valColor};">${escapeHtml(valRes.message || "")}</div>`;
      }
      return `
        <div class="plugin-drawer">
          <div class="plugin-drawer-grid">
            <label class="field-label">
              <span>Endpoint URL (full scheme + host)</span>
              <input type="text" class="field-input" id="plugHookUrl" data-webhook-url="true" value="${escapeHtml(cfg.endpoint_url || "")}" placeholder="api.example.com/mcp">
            </label>
            <label class="field-label">
              <span>Protocol</span>
              <select id="plugHookProto" class="field-input">
                <option value="rest" ${proto === "rest" ? "selected" : ""}>REST Webhook</option>
                <option value="mcp" ${proto === "mcp" ? "selected" : ""}>MCP Tool Server</option>
              </select>
            </label>
          </div>
          <label class="field-label">
            <span>Bearer Token ${cfg.has_auth_token ? '<span class="ws-badge ws-badge-ok" style="margin-left:6px;">Saved</span>' : ""}</span>
            <input type="password" class="field-input" id="plugHookToken" placeholder="${cfg.has_auth_token ? "Leave blank to keep saved token" : "Optional bearer auth token"}" autocomplete="off">
          </label>
          ${valHtml}
          <div class="plugin-drawer-actions">
            <button type="button" class="canvas-chip primary-chip" id="plugHookSaveBtn">Save</button>
            <button type="button" class="mini-btn" id="plugHookValidateBtn">Validate Connection</button>
            ${cfg.has_auth_token ? '<button type="button" class="mini-btn" id="plugHookClearTokenBtn" style="color:var(--danger);">Clear Token</button>' : ""}
          </div>
        </div>
      `;
    }

    return "";
  }

  function wirePluginDrawerEvents(card, plugin) {
    if (plugin.id === "hfss_pyaedt_bridge") {
      const saveBtn = card.querySelector("#plugHfssSaveBtn");
      const dlBtn = card.querySelector("#plugHfssDownloadBtn");
      if (saveBtn) {
        saveBtn.addEventListener("click", () => {
          const ver = card.querySelector("#plugHfssVer").value.trim() || "2024.2";
          const cores = Number(card.querySelector("#plugHfssCores").value) || 4;
          const headless = Boolean(card.querySelector("#plugHfssHeadless").checked);
          updatePluginState(
            plugin.id,
            { config: { aedt_version: ver, num_cores: cores, non_graphical: headless } },
            "Saved Ansys HFSS / PyAEDT bridge configuration."
          );
        });
      }
      if (dlBtn) {
        dlBtn.addEventListener("click", () => {
          triggerBrowserDownload("/api/plugins/hfss-bridge/script", "hfss_pyaedt_local_bridge.py");
          showToast("Downloading hfss_pyaedt_local_bridge.py...", "success");
        });
      }
    } else if (plugin.id === "touchstone_vna_importer") {
      const saveBtn = card.querySelector("#plugTouchSaveBtn");
      const openBtn = card.querySelector("#plugTouchOpenSmithBtn");
      if (saveBtn) {
        saveBtn.addEventListener("click", () => {
          const z0 = Number(card.querySelector("#plugTouchZ0").value) || 50;
          updatePluginState(
            plugin.id,
            { config: { default_z0_ohm: z0 } },
            `Saved Touchstone default Z0 = ${z0} Ω.`
          );
        });
      }
      if (openBtn) {
        openBtn.addEventListener("click", () => {
          switchWorkspace("chat");
          setCanvasOpen(true, "smith");
        });
      }
      card.querySelectorAll("[data-plug-sample]").forEach((btn) => {
        btn.addEventListener("click", () => {
          loadTouchstoneSample(btn.getAttribute("data-plug-sample"));
        });
      });
    } else if (plugin.id === "github_oss_exporter") {
      const saveBtn = card.querySelector("#plugOssSaveBtn");
      const expBtn = card.querySelector("#plugOssExportBtn");
      if (saveBtn) {
        saveBtn.addEventListener("click", () => {
          const lic = card.querySelector("#plugOssLicense").value || "MIT";
          const incReadme = Boolean(card.querySelector("#plugOssReadme").checked);
          updatePluginState(
            plugin.id,
            { config: { default_license: lic, include_readme: incReadme } },
            "Saved GitHub Open-Source Exporter settings."
          );
        });
      }
      if (expBtn) {
        expBtn.addEventListener("click", () => {
          const sel = card.querySelector("#plugOssProjectSelect");
          const pid = sel && sel.value;
          if (!pid) return;
          const proj = state.projects.find((p) => p.id === pid);
          exportProjectZip(pid, proj ? proj.name : pid);
        });
      }
    } else if (plugin.id === "custom_webhook_mcp") {
      const saveBtn = card.querySelector("#plugHookSaveBtn");
      const valBtn = card.querySelector("#plugHookValidateBtn");
      const clearTokBtn = card.querySelector("#plugHookClearTokenBtn");
      const collectConfig = () => {
        const endpoint_url = card.querySelector("#plugHookUrl").value.trim();
        const protocol = card.querySelector("#plugHookProto").value || "rest";
        const token = card.querySelector("#plugHookToken").value.trim();
        const cfg = { endpoint_url, protocol };
        if (token) cfg.auth_token = token;
        return cfg;
      };
      if (saveBtn) {
        saveBtn.addEventListener("click", async () => {
          saveBtn.disabled = true;
          try {
            state.webhookValidation = null;
            await updatePluginState(plugin.id, { config: collectConfig() }, "Saved Custom Webhook / MCP settings.");
          } finally {
            saveBtn.disabled = false;
          }
        });
      }
      if (valBtn) {
        valBtn.addEventListener("click", async () => {
          valBtn.disabled = true;
          try {
            const saved = await updatePluginState(plugin.id, { config: collectConfig() }, "");
            if (saved) await validateWebhookConnector();
          } finally {
            valBtn.disabled = false;
          }
        });
      }
      if (clearTokBtn) {
        clearTokBtn.addEventListener("click", async () => {
          clearTokBtn.disabled = true;
          try {
            const cfg = collectConfig();
            cfg.clear_auth_token = true;
            cfg.auth_token = "";
            await updatePluginState(plugin.id, { config: cfg }, "Cleared saved webhook bearer token.");
          } finally {
            clearTokBtn.disabled = false;
          }
        });
      }
    }
  }

  function renderPluginsWorkspace() {
    if (!el.pluginsGrid) return;
    if (state.plugins.length === 0) {
      el.pluginsGrid.innerHTML = '<div class="ws-empty" style="grid-column:1/-1;">Loading plugins &amp; connectors...</div>';
      return;
    }

    el.pluginsGrid.innerHTML = "";
    state.plugins.forEach((plugin) => {
      const isConnected = plugin.status === "connected";
      const isCollapsed = state.collapsedPlugins.has(plugin.id);
      const statusLabel = isConnected ? "Connected" : plugin.enabled ? "Standby" : "Disabled";

      const card = document.createElement("article");
      card.className = `plugin-card ${isConnected ? "connected" : ""}`;
      card.innerHTML = `
        <div class="ws-card-head">
          <div style="display:flex;flex-direction:column;gap:5px;">
            <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap;">
              <span class="plugin-status-dot ${isConnected ? "connected" : "standby"}" aria-hidden="true"></span>
              <h4>${escapeHtml(plugin.name)}</h4>
            </div>
            <div class="ws-card-meta">
              <span class="ws-badge ${isConnected ? "ws-badge-ok" : "ws-badge-muted"}">${escapeHtml(statusLabel)}</span>
              <span class="ws-badge">${escapeHtml(formatDomain(plugin.category))}</span>
            </div>
          </div>
          <label class="skill-toggle-switch" title="Enable or disable ${escapeHtml(plugin.name)}">
            <input type="checkbox" ${plugin.enabled ? "checked" : ""} aria-label="Toggle ${escapeHtml(plugin.name)}">
            <span></span>
          </label>
        </div>
        <p class="ws-card-desc">${escapeHtml(plugin.description || "")}</p>
        <div style="display:flex;justify-content:flex-end;">
          <button type="button" class="mini-btn" data-toggle-drawer="${escapeHtml(plugin.id)}">
            ${isCollapsed ? "Show Setup" : "Hide Setup"}
          </button>
        </div>
        ${isCollapsed ? "" : renderPluginDrawerHtml(plugin)}
      `;

      const cb = card.querySelector('.ws-card-head input[type="checkbox"]');
      cb.addEventListener("change", () => {
        updatePluginState(
          plugin.id,
          { enabled: cb.checked },
          `${plugin.name} ${cb.checked ? "enabled" : "disabled"}.`
        );
      });

      card.querySelector("[data-toggle-drawer]").addEventListener("click", () => {
        if (state.collapsedPlugins.has(plugin.id)) {
          state.collapsedPlugins.delete(plugin.id);
        } else {
          state.collapsedPlugins.add(plugin.id);
        }
        renderPluginsWorkspace();
      });

      if (!isCollapsed) {
        wirePluginDrawerEvents(card, plugin);
      }
      el.pluginsGrid.appendChild(card);
    });
  }

  async function fetchPlugins() {
    try {
      const resp = await apiFetch("/api/plugins");
      if (!resp.ok) return;
      const data = await resp.json();
      state.plugins = Array.isArray(data.plugins) ? data.plugins : [];
      renderPluginsWorkspace();
    } catch (_err) {
      renderPluginsWorkspace();
    }
  }

  // ---------------------------------------------------------------------------
  // Workspace 4: Design System Showcase & Live Multi-Port S-Parameter Preview
  // ---------------------------------------------------------------------------
  function drawDesignSystemChartPreview() {
    const canvas = el.dsChartPreviewCanvas;
    if (!canvas) return;
    const rect = canvas.getBoundingClientRect();
    if (rect.width < 40) return;

    const dpr = Math.min(window.devicePixelRatio || 1, 2.5);
    const w = Math.max(280, Math.floor(rect.width));
    const h = Math.max(180, Math.floor(rect.height || 220));
    if (canvas.width !== Math.floor(w * dpr) || canvas.height !== Math.floor(h * dpr)) {
      canvas.width = Math.floor(w * dpr);
      canvas.height = Math.floor(h * dpr);
    }
    const ctx = canvas.getContext("2d");
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);

    const pal = smithPalette();
    ctx.fillStyle = pal.bg;
    ctx.fillRect(0, 0, w, h);

    const padL = 48;
    const padR = 18;
    const padT = 28;
    const padB = 30;
    const pw = Math.max(100, w - padL - padR);
    const ph = Math.max(80, h - padT - padB);

    const fMin = 3.0;
    const fMax = 4.0;
    const yMin = -40;
    const yMax = 0;

    const fToX = (f) => padL + ((f - fMin) / (fMax - fMin)) * pw;
    const dbToY = (db) => padT + ((yMax - Math.max(yMin, Math.min(yMax, db))) / (yMax - yMin)) * ph;

    ctx.strokeStyle = pal.grid;
    ctx.lineWidth = 1;
    [0, -10, -20, -30, -40].forEach((db) => {
      const y = dbToY(db);
      ctx.beginPath();
      ctx.moveTo(padL, y);
      ctx.lineTo(padL + pw, y);
      ctx.stroke();
      ctx.fillStyle = pal.muted;
      ctx.font = "11px monospace";
      ctx.textAlign = "right";
      ctx.fillText(`${db} dB`, padL - 6, y + 4);
    });

    ctx.save();
    ctx.strokeStyle = pal.amber;
    ctx.setLineDash([5, 4]);
    ctx.lineWidth = 1.1;
    const y10 = dbToY(-10);
    ctx.beginPath();
    ctx.moveTo(padL, y10);
    ctx.lineTo(padL + pw, y10);
    ctx.stroke();
    ctx.restore();

    const N = 120;
    const freqs = [];
    const s11 = [];
    const s21 = [];
    const s31 = [];
    const s41 = [];
    for (let i = 0; i <= N; i += 1) {
      const f = fMin + (i / N) * (fMax - fMin);
      const df = f - 3.5;
      freqs.push(f);
      s11.push(-2.2 - 22.8 * Math.exp(-(df * df) / (2 * 0.085 * 0.085)));
      s21.push(-22.5 + 3.8 * Math.exp(-(df * df) / (2 * 0.14 * 0.14)) - 1.1 * Math.sin(df * 7));
      s31.push(-26.0 + 3.2 * Math.exp(-((df - 0.04) * (df - 0.04)) / (2 * 0.16 * 0.16)));
      s41.push(-30.5 + 3.5 * Math.exp(-((df + 0.05) * (df + 0.05)) / (2 * 0.18 * 0.18)));
    }

    const drawTrace = (vals, color, lw) => {
      ctx.strokeStyle = color;
      ctx.lineWidth = lw;
      ctx.beginPath();
      freqs.forEach((f, idx) => {
        const px = fToX(f);
        const py = dbToY(vals[idx]);
        if (idx === 0) ctx.moveTo(px, py);
        else ctx.lineTo(px, py);
      });
      ctx.stroke();
    };

    drawTrace(s11, pal.raw, 2.6);
    drawTrace(s21, pal.s21, 2.0);
    drawTrace(s31, pal.s31, 2.0);
    drawTrace(s41, pal.s41, 2.0);

    ctx.fillStyle = pal.muted;
    ctx.font = "11px monospace";
    ctx.textAlign = "left";
    ctx.fillText("3.00 GHz", padL, h - 8);
    ctx.textAlign = "center";
    ctx.fillText("3.50 GHz (5G n78)", padL + pw * 0.5, h - 8);
    ctx.textAlign = "right";
    ctx.fillText("4.00 GHz", padL + pw, h - 8);

    const legend = [
      { label: "S11 (Gold)", color: pal.raw },
      { label: "S21 (Cyan)", color: pal.s21 },
      { label: "S31 (Emerald)", color: pal.s31 },
      { label: "S41 (Violet)", color: pal.s41 },
    ];
    ctx.font = "600 11px monospace";
    ctx.textAlign = "left";
    let lx = padL + 6;
    legend.forEach((item) => {
      ctx.fillStyle = item.color;
      ctx.fillRect(lx, 9, 12, 3.5);
      ctx.fillText(item.label, lx + 16, 15);
      lx += 16 + ctx.measureText(item.label).width + 14;
    });
  }

  function renderDesignSystem() {
    const isDark = state.theme === "dark";
    if (el.dsThemePill) {
      el.dsThemePill.textContent = isDark ? "Obsidian Dark" : "Warm Ivory Light";
    }
    if (el.dsThemeToggleBtn) {
      el.dsThemeToggleBtn.textContent = isDark
        ? "Switch to Warm Ivory (Light)"
        : "Switch to Obsidian (Dark)";
    }

    if (el.dsSwatchGrid) {
      el.dsSwatchGrid.innerHTML = DS_COLOR_TOKENS.map((item) => {
        const raw = getCssToken(item.token, "");
        const hex = colorToHex(raw);
        return `
          <div class="ds-swatch-card">
            <div class="ds-swatch-chip" style="background:var(${escapeHtml(item.token)});"></div>
            <div class="ds-swatch-meta">
              <strong>${escapeHtml(item.label)}</strong>
              <code>${escapeHtml(item.token)}</code>
              <span>${escapeHtml(hex)}</span>
            </div>
          </div>`;
      }).join("");
    }

    if (el.dsRfPaletteGrid) {
      el.dsRfPaletteGrid.innerHTML = DS_RF_TOKENS.map((item) => {
        const hex = colorToHex(getCssToken(item.token, ""));
        return `
          <div class="kpi-tile" style="display:flex;align-items:center;gap:10px;">
            <span style="width:14px;height:14px;border-radius:50%;flex-shrink:0;background:var(${escapeHtml(item.token)});"></span>
            <div>
              <div class="kpi-label">${escapeHtml(item.label)}</div>
              <div class="kpi-val" style="font-size:0.82rem;">${escapeHtml(hex)}</div>
            </div>
          </div>`;
      }).join("");
    }

    drawDesignSystemChartPreview();
  }

  // ---------------------------------------------------------------------------
  // Progress Indicator
  // ---------------------------------------------------------------------------
  function setProgressStage(stageIdx) {
    el.progressTray.querySelectorAll(".prog-step").forEach((stepEl) => {
      const idx = Number(stepEl.getAttribute("data-stage"));
      stepEl.classList.toggle("active", idx === stageIdx);
      stepEl.classList.toggle("done", idx < stageIdx);
    });
  }

  function startProgressIndicator(queryText, isFollowup, pendingAttachments) {
    showError("");
    state.generating = true;
    updateSendButtonState();
    renderSuggestionCards();

    el.progressTray.classList.remove("hidden");
    setProgressStage(0);

    el.welcomeScreen.classList.add("hidden");
    el.chatThread.classList.remove("hidden");

    if (!isFollowup) {
      setUserBubbleContent(el.userPromptBubble, queryText, pendingAttachments);
      el.assistantTurn.classList.add("hidden");
      el.followupTurns.innerHTML = "";
    }

    el.genCardTitle.textContent = isFollowup
      ? `Thinking about "${queryText}"...`
      : `Reasoning & preparing Canvas for "${queryText}"...`;
    el.generatingTurn.classList.remove("hidden");
    el.chatScroll.scrollTop = el.chatScroll.scrollHeight;

    if (state.progressTimer) window.clearInterval(state.progressTimer);
    let stage = 0;
    state.progressTimer = window.setInterval(() => {
      if (stage < 2) {
        stage += 1;
        setProgressStage(stage);
      }
    }, 1050);
  }

  function stopProgressIndicator() {
    state.generating = false;
    if (state.progressTimer) {
      window.clearInterval(state.progressTimer);
      state.progressTimer = null;
    }
    el.progressTray.classList.add("hidden");
    el.generatingTurn.classList.add("hidden");
    updateSendButtonState();
    renderSuggestionCards();
  }

  // ---------------------------------------------------------------------------
  // Universal Multimodal File & Image Attachment Helpers
  // ---------------------------------------------------------------------------
  function getFileExt(filename) {
    const clean = String(filename || "").trim();
    const dot = clean.lastIndexOf(".");
    return dot >= 0 ? clean.slice(dot).toLowerCase() : "";
  }

  function isSafePreviewSrc(url) {
    if (!url || typeof url !== "string") return false;
    const trimmed = url.trim();
    return trimmed.startsWith("data:image/") || trimmed.startsWith("blob:");
  }

  function formatAttachmentBadge(filename, kind) {
    const ext = getFileExt(filename).replace(/^\./, "");
    if (ext) return ext.toUpperCase().slice(0, 4);
    if (kind === "image") return "IMG";
    if (kind === "touchstone") return "RF";
    return "FILE";
  }

  function renderAttachmentPreviewTray() {
    if (!el.attachmentPreviewTray) return;
    if (el.attachTouchstoneBtn) {
      el.attachTouchstoneBtn.classList.toggle("has-files", state.pendingFiles.length > 0);
    }
    if (state.pendingFiles.length === 0) {
      el.attachmentPreviewTray.classList.add("hidden");
      el.attachmentPreviewTray.innerHTML = "";
      return;
    }

    el.attachmentPreviewTray.innerHTML = state.pendingFiles
      .map((item) => {
        const mediaHtml =
          item.isImage && isSafePreviewSrc(item.previewUrl)
            ? `<img src="${escapeHtml(item.previewUrl)}" alt="${escapeHtml(item.name)}" class="attachment-chip-thumb">`
            : `<span class="attachment-chip-icon">${escapeHtml(formatAttachmentBadge(item.name, item.isImage ? "image" : "file"))}</span>`;
        return `
          <div class="attachment-chip" data-att-id="${escapeHtml(item.id)}">
            ${mediaHtml}
            <div class="attachment-chip-info">
              <span class="attachment-chip-name" title="${escapeHtml(item.name)}">${escapeHtml(item.name)}</span>
              <span class="attachment-chip-meta">${escapeHtml(formatSize(item.size))}</span>
            </div>
            <button type="button" class="attachment-chip-remove" data-remove-att="${escapeHtml(item.id)}" aria-label="Remove ${escapeHtml(item.name)}" title="Remove">&times;</button>
          </div>
        `;
      })
      .join("");

    el.attachmentPreviewTray.classList.remove("hidden");
    el.attachmentPreviewTray.querySelectorAll("[data-remove-att]").forEach((btn) => {
      btn.addEventListener("click", () => {
        removePendingFile(btn.getAttribute("data-remove-att"));
      });
    });
  }

  function addPendingFiles(fileList) {
    const incoming = Array.from(fileList || []);
    if (incoming.length === 0) return;

    let added = 0;
    for (const file of incoming) {
      if (!file || typeof file.name !== "string") continue;
      if (state.pendingFiles.length >= MAX_CHAT_FILES) {
        showToast(`Maximum ${MAX_CHAT_FILES} files per message.`, "error");
        break;
      }
      const ext = getFileExt(file.name);
      if (BLOCKED_CHAT_EXTS.has(ext)) {
        showToast(`Blocked executable file "${file.name}" (${ext}).`, "error");
        continue;
      }
      if (!ALLOWED_CHAT_EXTS.has(ext)) {
        showToast(`Unsupported file type "${ext || "unknown"}" for "${file.name}".`, "error");
        continue;
      }
      if (file.size === 0) {
        showToast(`File "${file.name}" is empty.`, "error");
        continue;
      }
      if (file.size > MAX_CHAT_FILE_BYTES) {
        showToast(`"${file.name}" exceeds the 10 MB per-file limit.`, "error");
        continue;
      }

      const isImage = IMAGE_CHAT_EXTS.has(ext) || String(file.type || "").startsWith("image/");
      let previewUrl = "";
      if (isImage && typeof URL !== "undefined" && typeof URL.createObjectURL === "function") {
        try {
          previewUrl = URL.createObjectURL(file);
        } catch (_err) {
          previewUrl = "";
        }
      }

      state.pendingFiles.push({
        id: `att_${Date.now()}_${Math.random().toString(36).slice(2, 8)}`,
        file,
        name: file.name,
        ext,
        size: file.size,
        isImage,
        previewUrl,
      });
      added += 1;
    }

    if (added > 0) {
      renderAttachmentPreviewTray();
      updateSendButtonState();
    }
  }

  function removePendingFile(attId) {
    const idx = state.pendingFiles.findIndex((item) => item.id === attId);
    if (idx < 0) return;
    const removed = state.pendingFiles.splice(idx, 1)[0];
    if (removed && removed.previewUrl && removed.previewUrl.startsWith("blob:")) {
      try {
        URL.revokeObjectURL(removed.previewUrl);
      } catch (_err) {
        // Ignore
      }
    }
    renderAttachmentPreviewTray();
    updateSendButtonState();
  }

  function clearPendingFiles(revokeUrls) {
    if (revokeUrls !== false) {
      state.pendingFiles.forEach((item) => {
        if (item.previewUrl && item.previewUrl.startsWith("blob:")) {
          try {
            URL.revokeObjectURL(item.previewUrl);
          } catch (_err) {
            // Ignore
          }
        }
      });
    }
    state.pendingFiles = [];
    renderAttachmentPreviewTray();
    updateSendButtonState();
  }

  function renderUserBubbleAttachmentsHtml(attachments) {
    if (!Array.isArray(attachments) || attachments.length === 0) return "";
    const itemsHtml = attachments
      .map((att) => {
        if (!att || typeof att !== "object") return "";
        const fname = att.filename || att.name || "file";
        const preview = att.preview_data_url || att.previewUrl || "";
        const isImg = att.kind === "image" || att.isImage;
        if (isImg && isSafePreviewSrc(preview)) {
          return `
            <div class="bubble-att-image-card">
              <img src="${escapeHtml(preview)}" alt="${escapeHtml(fname)}" class="bubble-att-thumb" loading="lazy">
              <span class="bubble-att-caption" title="${escapeHtml(fname)}">${escapeHtml(fname)}</span>
            </div>
          `;
        }
        const badge = formatAttachmentBadge(fname, att.kind);
        const subMeta =
          att.kind === "touchstone" && att.n_ports
            ? ` · ${att.n_ports}P`
            : att.size_bytes || att.size
            ? ` · ${formatSize(att.size_bytes || att.size)}`
            : "";
        return `
          <span class="bubble-att-chip" title="${escapeHtml(fname)}">
            <span class="bubble-att-badge">${escapeHtml(badge)}</span>
            <span class="bubble-att-name">${escapeHtml(fname)}${escapeHtml(subMeta)}</span>
          </span>
        `;
      })
      .filter(Boolean)
      .join("");
    if (!itemsHtml) return "";
    return `<div class="bubble-attachments">${itemsHtml}</div>`;
  }

  function setUserBubbleContent(bubbleEl, text, attachments) {
    if (!bubbleEl) return;
    const attHtml = renderUserBubbleAttachmentsHtml(attachments);
    const textHtml = text ? `<div class="bubble-text">${escapeHtml(text)}</div>` : "";
    bubbleEl.innerHTML = `${attHtml}${textHtml}`;
  }

  const SEND_ARROW_SVG =
    '<svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="2.3" stroke-linecap="round" stroke-linejoin="round">' +
    '<line x1="12" y1="19" x2="12" y2="5" />' +
    '<polyline points="5 12 12 5 19 12" />' +
    "</svg>";

  function updateSendButtonState() {
    const hasInput = el.promptInput.value.trim().length >= 1 || state.pendingFiles.length > 0;
    el.sendBtn.disabled = state.generating || !hasInput;
    el.sendBtn.classList.toggle("ready", !state.generating && hasInput);
    if (state.generating) {
      el.sendBtn.innerHTML = '<span class="btn-spinner" aria-hidden="true"></span>';
      el.sendBtn.title = "Generating response...";
    } else {
      el.sendBtn.innerHTML = SEND_ARROW_SVG;
      el.sendBtn.title = "Send (Enter)";
    }
  }

  // ---------------------------------------------------------------------------
  // Rendering: Welcome, Sidebar Recent, Structured Concept, Multi-Turn Follow-Ups
  // ---------------------------------------------------------------------------
  function renderSuggestionCards() {
    el.suggestionGrid.innerHTML = "";
    SUGGESTION_CARDS.forEach((card) => {
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = "suggestion-card";
      btn.disabled = state.generating;
      btn.innerHTML = `
        <div>
          <div class="suggestion-title">${escapeHtml(card.title)}</div>
          <div class="suggestion-sub">${escapeHtml(card.subtitle)}</div>
        </div>
        <div class="suggestion-footer">
          <span class="suggestion-tag">${escapeHtml(card.tag)}</span>
          <span class="suggestion-icon" aria-hidden="true">${suggestionSvg(card.icon)}</span>
        </div>
      `;
      btn.addEventListener("click", () => {
        submitMessage(card.query, card.title, true);
      });
      el.suggestionGrid.appendChild(btn);
    });
  }

  function loadLocalRecentSlugs() {
    try {
      const raw = window.localStorage.getItem(RECENT_SLUGS_STORAGE_KEY);
      const parsed = raw ? JSON.parse(raw) : [];
      state.localRecentSlugs = Array.isArray(parsed)
        ? parsed.map((s) => String(s || "").trim()).filter(Boolean).slice(0, 20)
        : [];
    } catch (_err) {
      state.localRecentSlugs = [];
    }
  }

  function rememberLocalSlug(slug) {
    const clean = String(slug || "").trim();
    if (!clean) return;
    state.localRecentSlugs = [clean, ...state.localRecentSlugs.filter((s) => s !== clean)].slice(0, 20);
    try {
      window.localStorage.setItem(RECENT_SLUGS_STORAGE_KEY, JSON.stringify(state.localRecentSlugs));
    } catch (_err) {
      // Ignore
    }
  }

  function renderRecentList() {
    el.recentList.innerHTML = "";
    const localSet = new Set(state.localRecentSlugs || []);
    const topicBySlug = new Map(state.topics.map((t) => [t.slug, t]));

    // Browser-session-isolated recent items first; fallback to clearly labeled Showcase Presets on fresh browsers
    const orderedPersonal = [];
    state.localRecentSlugs.forEach((slug) => {
      if (topicBySlug.has(slug)) orderedPersonal.push(topicBySlug.get(slug));
    });

    const visibleItems = orderedPersonal.slice();
    const presetSlugs = new Set();
    if (visibleItems.length === 0) {
      const presets = Array.isArray(state.presets) && state.presets.length
        ? state.presets
        : SUGGESTION_CARDS.map((c) => ({ label: c.title, query: c.query, slug: "" }));
      presets.forEach((p) => {
        const matched = p.slug && topicBySlug.has(p.slug) ? topicBySlug.get(p.slug) : null;
        if (matched) {
          presetSlugs.add(matched.slug);
          visibleItems.push(matched);
        } else {
          visibleItems.push({
            slug: p.slug || "",
            topic_title: p.label || p.query,
            _presetQuery: p.query,
            _isPreset: true,
          });
        }
      });
    }

    el.recentCount.textContent = String(orderedPersonal.length);
    if (visibleItems.length === 0) {
      el.recentList.innerHTML = '<div class="recent-empty sidebar-label">No concepts saved yet</div>';
      return;
    }

    visibleItems.forEach((topic) => {
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = "recent-item";
      if (topic.slug && topic.slug === state.activeSlug && state.activeWorkspace === "chat") {
        btn.classList.add("active");
      }
      const isPresetItem = Boolean(topic._isPreset || presetSlugs.has(topic.slug)) && !localSet.has(topic.slug);
      btn.title = topic.topic_title;
      const badgeHtml = isPresetItem ? '<span class="ws-badge" style="font-size:0.62rem;padding:1px 5px;margin-left:auto;">Preset</span>' : "";
      btn.innerHTML = `${chatItemSvg()}<span class="recent-item-title">${escapeHtml(topic.topic_title)}</span>${badgeHtml}`;
      btn.addEventListener("click", () => {
        closeMobileSidebar();
        switchWorkspace("chat");
        if (topic._presetQuery) {
          submitMessage(topic._presetQuery, topic.topic_title, true);
        } else {
          loadSavedTopic(topic.slug);
        }
      });
      el.recentList.appendChild(btn);
    });
  }

  function renderIntuitionSection(detail) {
    const concept = detail.concept;
    const intuition = concept.intuition || {};
    const summaryTable = concept.summary_table;
    const glossary = concept.units_glossary || [];
    const keyframes = detail.keyframes || [];

    const takeawaysHtml = (intuition.key_takeaways || [])
      .map((item) => `<li>${escapeHtml(item)}</li>`)
      .join("");

    const miscRows = (intuition.common_misconceptions || [])
      .map(
        (m) => `
        <tr>
          <td><strong>${escapeHtml(m.misconception)}</strong></td>
          <td>${escapeHtml(m.correction)}</td>
        </tr>`
      )
      .join("");

    let summaryTableHtml = "";
    if (summaryTable && Array.isArray(summaryTable.headers) && Array.isArray(summaryTable.rows)) {
      const ths = summaryTable.headers.map((h) => `<th>${escapeHtml(h)}</th>`).join("");
      const trs = summaryTable.rows
        .map((r) => `<tr>${r.map((c) => `<td>${escapeHtml(c)}</td>`).join("")}</tr>`)
        .join("");
      summaryTableHtml = `
        <div class="card-block">
          <h4>Engineering Reference Table</h4>
          <p class="table-caption">${escapeHtml(summaryTable.caption || "")}</p>
          <div class="table-wrap">
            <table class="data-table">
              <thead><tr>${ths}</tr></thead>
              <tbody>${trs}</tbody>
            </table>
          </div>
        </div>`;
    }

    const glossaryHtml = glossary
      .map(
        (g) => `
        <div class="glossary-item">
          <div class="glossary-top">
            <span class="glossary-sym">${escapeHtml(g.symbol)}</span>
            <span class="glossary-name">${escapeHtml(g.name)}</span>
          </div>
          <p class="glossary-conv">${escapeHtml(g.convention)}</p>
        </div>`
      )
      .join("");

    let keyframesHtml = "";
    if (keyframes.length > 0) {
      const cards = keyframes
        .map(
          (kf) => `
          <figure class="keyframe-card">
            <img src="${escapeHtml(kf.url)}" alt="${escapeHtml(kf.annotation || kf.key)}" loading="lazy">
            <figcaption class="keyframe-body">
              <div class="keyframe-ann">${escapeHtml(kf.annotation || kf.key)}</div>
              <p class="keyframe-cap">${escapeHtml(kf.caption || "")}</p>
            </figcaption>
          </figure>`
        )
        .join("");
      keyframesHtml = `
        <div class="card-block">
          <h4>Motion Keyframes</h4>
          <div class="keyframe-grid">${cards}</div>
        </div>`;
    }

    el.secIntuition.innerHTML = `
      <div class="section-heading">
        <h3>Intuition &amp; Physical Model</h3>
        <span class="section-tag">30s Overview</span>
      </div>
      <div class="card-block">
        <p class="prose">${escapeHtml(intuition.summary_30s || "")}</p>
      </div>
      <div class="analogy-box">
        <div class="analogy-eyebrow">Physical Analogy</div>
        <p>${escapeHtml(intuition.physical_analogy || "")}</p>
      </div>
      <div class="card-block">
        <h4>Key Takeaways</h4>
        <ul class="bullet-list">${takeawaysHtml}</ul>
      </div>
      <div class="card-block">
        <h4>Common Misconceptions vs. RF Reality</h4>
        <div class="table-wrap">
          <table class="data-table">
            <thead>
              <tr>
                <th style="width:38%;">Misconception</th>
                <th>Physical Correction</th>
              </tr>
            </thead>
            <tbody>${miscRows}</tbody>
          </table>
        </div>
      </div>
      ${summaryTableHtml}
      <div class="card-block">
        <h4>Units &amp; Notation Glossary</h4>
        <div class="glossary-grid">${glossaryHtml}</div>
      </div>
      ${keyframesHtml}
    `;
  }

  function renderMathSection(detail) {
    const equations = detail.concept.equations || [];
    const cardsHtml = equations
      .map((eq) => {
        const baseUrl = `/api/equation/${encodeURIComponent(detail.slug)}/${encodeURIComponent(eq.id)}.png`;
        const themedUrl = `${baseUrl}?theme=${encodeURIComponent(state.theme)}`;
        const varRows = (eq.variables || [])
          .map(
            (v) => `
            <tr>
              <td><code>${escapeHtml(v.symbol)}</code></td>
              <td>${escapeHtml(v.meaning)}</td>
              <td><code>${escapeHtml(v.unit)}</code></td>
            </tr>`
          )
          .join("");

        return `
          <div class="eq-card">
            <div class="eq-header">
              <div class="eq-title-group">
                <span class="eq-step">Step ${escapeHtml(eq.step_number)}</span>
                <h4>${escapeHtml(eq.title)}</h4>
              </div>
              <div class="eq-actions">
                <button type="button" class="mini-btn toggle-latex-btn" data-eq-id="${escapeHtml(eq.id)}">LaTeX</button>
                <button type="button" class="mini-btn copy-latex-btn" data-latex="${escapeHtml(eq.latex)}">Copy</button>
              </div>
            </div>
            <div class="eq-render-box">
              <img src="${escapeHtml(themedUrl)}" data-eq-base="${escapeHtml(baseUrl)}" alt="${escapeHtml(eq.title)}" loading="lazy">
              <span class="eq-latex-fallback hidden">${escapeHtml(eq.latex)}</span>
            </div>
            <pre class="eq-latex-raw hidden" id="raw-${escapeHtml(eq.id)}">${escapeHtml(eq.latex)}</pre>
            <p class="prose">${escapeHtml(eq.derivation_notes || "")}</p>
            <div class="table-wrap">
              <table class="data-table">
                <thead>
                  <tr>
                    <th style="width:18%;">Symbol</th>
                    <th>Physical Meaning</th>
                    <th style="width:20%;">Unit</th>
                  </tr>
                </thead>
                <tbody>${varRows}</tbody>
              </table>
            </div>
            <div class="example-box">
              <strong>Worked Example:</strong> ${escapeHtml(eq.typical_value_example || "")}
            </div>
          </div>`;
      })
      .join("");

    el.secMath.innerHTML = `
      <div class="section-heading">
        <h3>Mathematical &amp; RF Derivation</h3>
        <span class="section-tag">${equations.length} equations</span>
      </div>
      ${cardsHtml}
    `;

    el.secMath.querySelectorAll(".eq-render-box img").forEach((img) => {
      img.addEventListener("error", () => {
        img.classList.add("hidden");
        const fb = img.parentElement.querySelector(".eq-latex-fallback");
        if (fb) fb.classList.remove("hidden");
      });
    });

    el.secMath.querySelectorAll(".toggle-latex-btn").forEach((btn) => {
      btn.addEventListener("click", () => {
        const id = btn.getAttribute("data-eq-id");
        const raw = document.getElementById(`raw-${id}`);
        if (raw) {
          const isHidden = raw.classList.toggle("hidden");
          btn.textContent = isHidden ? "LaTeX" : "Hide LaTeX";
        }
      });
    });

    el.secMath.querySelectorAll(".copy-latex-btn").forEach((btn) => {
      btn.addEventListener("click", async () => {
        const latex = btn.getAttribute("data-latex") || "";
        try {
          await copyTextToClipboard(latex);
          btn.textContent = "Copied";
          window.setTimeout(() => {
            btn.textContent = "Copy";
          }, 1300);
        } catch (_err) {
          btn.textContent = "Copy";
        }
      });
    });
  }

  function renderHfssSection(detail) {
    const insights = detail.concept.hfss_lab_insights || {};
    const hfssItems = (insights.ansys_hfss_setup || []).map((i) => `<li>${escapeHtml(i)}</li>`).join("");
    const vnaItems = (insights.hardware_vna_tips || []).map((i) => `<li>${escapeHtml(i)}</li>`).join("");
    const debugRows = (insights.debugging_checklist || [])
      .map(
        (d) => `
        <tr>
          <td><strong>${escapeHtml(d.symptom)}</strong></td>
          <td>${escapeHtml(d.likely_cause)}</td>
          <td>${escapeHtml(d.fix)}</td>
        </tr>`
      )
      .join("");

    el.secHfss.innerHTML = `
      <div class="section-heading">
        <h3>Ansys HFSS &amp; Hardware Lab Insights</h3>
        <span class="section-tag">Bench &amp; Sim</span>
      </div>
      <div class="hfss-grid">
        <div class="card-block">
          <h4>Ansys HFSS Setup</h4>
          <ul class="check-list">${hfssItems}</ul>
        </div>
        <div class="card-block">
          <h4>Hardware &amp; VNA Bench Tips</h4>
          <ul class="check-list">${vnaItems}</ul>
        </div>
      </div>
      <div class="card-block">
        <h4>RF Debugging Checklist</h4>
        <div class="table-wrap">
          <table class="data-table">
            <thead>
              <tr>
                <th style="width:28%;">Symptom</th>
                <th style="width:34%;">Likely Cause</th>
                <th>Engineering Fix</th>
              </tr>
            </thead>
            <tbody>${debugRows}</tbody>
          </table>
        </div>
      </div>
    `;
  }

  function renderCueCardsSection(detail) {
    const allCards = detail.concept.cue_cards || [];
    const filter = state.cueFilter;
    const visible = filter === "all" ? allCards : allCards.filter((c) => c.difficulty === filter);
    const revealedCount = visible.filter((c) => state.flippedCards.has(c.id)).length;

    const filtersHtml = [
      { key: "all", label: `All (${allCards.length})` },
      { key: "core", label: "Core" },
      { key: "applied", label: "Applied" },
      { key: "lab_debug", label: "Lab Debug" },
    ]
      .map(
        (f) =>
          `<button type="button" class="filter-pill ${filter === f.key ? "active" : ""}" data-diff="${f.key}">${escapeHtml(f.label)}</button>`
      )
      .join("");

    const cardsHtml = visible
      .map((card) => {
        const flipped = state.flippedCards.has(card.id);
        const diff = card.difficulty || "core";
        const tagsHtml = (card.tags || []).map((t) => `<span class="cue-tag">#${escapeHtml(t)}</span>`).join("");

        return `
          <div class="cue-card ${flipped ? "is-flipped" : ""}" role="button" tabindex="0" aria-pressed="${flipped ? "true" : "false"}" data-card-id="${escapeHtml(card.id)}">
            <div class="cue-card-inner">
              <div class="cue-face cue-front">
                <div class="cue-face-top">
                  <span class="cue-id">${escapeHtml(card.id)} &middot; Question</span>
                  <span class="diff-badge diff-${escapeHtml(diff)}">${escapeHtml(formatDifficulty(diff))}</span>
                </div>
                <p class="cue-question">${escapeHtml(card.question)}</p>
                <div class="cue-footer">
                  <div class="cue-tags">${tagsHtml}</div>
                  <span class="flip-hint">Flip to reveal &rarr;</span>
                </div>
              </div>
              <div class="cue-face cue-back">
                <div class="cue-face-top">
                  <span class="cue-id">${escapeHtml(card.id)} &middot; Answer</span>
                  <span class="diff-badge diff-${escapeHtml(diff)}">${escapeHtml(formatDifficulty(diff))}</span>
                </div>
                <p class="cue-answer">${escapeHtml(card.answer)}</p>
                <div class="cue-footer">
                  <div class="cue-tags">${tagsHtml}</div>
                  <span class="flip-hint">&larr; Flip back</span>
                </div>
              </div>
            </div>
          </div>`;
      })
      .join("");

    el.secCues.innerHTML = `
      <div class="section-heading">
        <h3>Active-Recall Cue Cards</h3>
        <span class="section-tag">Click to flip</span>
      </div>
      <div class="cue-toolbar">
        <div class="filter-pills" role="group" aria-label="Filter cue cards">${filtersHtml}</div>
        <div class="cue-controls">
          <span class="cue-progress" id="cueProgressText">${revealedCount}/${visible.length}</span>
          <button type="button" class="mini-btn" id="flipAllCuesBtn">Flip All</button>
          <button type="button" class="mini-btn" id="resetAllCuesBtn">Reset</button>
        </div>
      </div>
      <div class="cue-grid">${cardsHtml || '<div class="recent-empty">No cue cards match this filter.</div>'}</div>
    `;

    el.secCues.querySelectorAll(".filter-pill").forEach((btn) => {
      btn.addEventListener("click", () => {
        state.cueFilter = btn.getAttribute("data-diff") || "all";
        renderCueCardsSection(detail);
      });
    });

    const flipAllBtn = document.getElementById("flipAllCuesBtn");
    const resetAllBtn = document.getElementById("resetAllCuesBtn");
    if (flipAllBtn) {
      flipAllBtn.addEventListener("click", () => {
        visible.forEach((c) => state.flippedCards.add(c.id));
        renderCueCardsSection(detail);
      });
    }
    if (resetAllBtn) {
      resetAllBtn.addEventListener("click", () => {
        visible.forEach((c) => state.flippedCards.delete(c.id));
        renderCueCardsSection(detail);
      });
    }

    el.secCues.querySelectorAll(".cue-card").forEach((cardEl) => {
      const toggle = () => {
        const cid = cardEl.getAttribute("data-card-id");
        if (!cid) return;
        const nowFlipped = !state.flippedCards.has(cid);
        if (nowFlipped) state.flippedCards.add(cid);
        else state.flippedCards.delete(cid);
        cardEl.classList.toggle("is-flipped", nowFlipped);
        cardEl.setAttribute("aria-pressed", nowFlipped ? "true" : "false");
        const countEl = document.getElementById("cueProgressText");
        if (countEl) {
          const rev = visible.filter((c) => state.flippedCards.has(c.id)).length;
          countEl.textContent = `${rev}/${visible.length}`;
        }
      };
      cardEl.addEventListener("click", toggle);
      cardEl.addEventListener("keydown", (evt) => {
        if (evt.key === "Enter" || evt.key === " ") {
          evt.preventDefault();
          toggle();
        }
      });
    });
  }

  function renderFollowupTurns(history) {
    el.followupTurns.innerHTML = "";
    const followups = (history || []).filter((t) => !t.is_initial_concept);

    followups.forEach((turn) => {
      if (turn.role === "user") {
        const wrap = document.createElement("div");
        wrap.className = "user-turn";
        const bubble = document.createElement("div");
        bubble.className = "user-bubble";
        setUserBubbleContent(bubble, turn.text, turn.attachments);
        wrap.appendChild(bubble);
        el.followupTurns.appendChild(wrap);
      } else {
        const article = document.createElement("article");
        article.className = "assistant-turn";
        const thinkingHtml = renderThinkingDrawerHtml(turn.thinking_summary, turn.ai_mode, turn.model);
        const bodyHtml = renderMarkdownToHtml(turn.text);
        const citesHtml = renderCitationsHtml(turn.citations);
        const dlCardsHtml = renderDownloadCardsHtml(turn.generated_downloads);

        article.innerHTML = `
          <div class="assistant-avatar" aria-hidden="true">${sparkleSvg(18)}</div>
          <div class="assistant-body">
            ${thinkingHtml}
            ${bodyHtml ? `<div class="followup-prose">${bodyHtml}</div>` : ""}
            ${citesHtml ? `<div class="citations-row">${citesHtml}</div>` : ""}
            ${dlCardsHtml ? `<div class="chat-download-cards">${dlCardsHtml}</div>` : ""}
            ${state.activeSlug ? '<div class="export-toolbar" role="group" aria-label="Export study artifacts"></div>' : ""}
          </div>
        `;
        el.followupTurns.appendChild(article);
        wireThinkingDrawerLabels(article);
        const bar = article.querySelector(".export-toolbar");
        if (bar) populateExportToolbar(bar);
      }
    });
  }

  function showWelcomeScreen() {
    state.activeSlug = null;
    state.activeDetail = null;
    state.chatHistory = [];
    state.flippedCards = new Set();
    state.cueFilter = "all";
    showError("");

    cancelAllAnimationLoops();
    clearMotionFrame();
    switchWorkspace("chat");
    setCanvasOpen(false);
    el.chatThread.classList.add("hidden");
    el.assistantTurn.classList.add("hidden");
    el.generatingTurn.classList.add("hidden");
    el.followupTurns.innerHTML = "";
    el.welcomeScreen.classList.remove("hidden");
    el.promptInput.value = "";
    autoResizePromptInput();
    updateSendButtonState();
    renderRecentList();
    el.chatScroll.scrollTop = 0;
    el.promptInput.focus();
  }

  function renderActiveConcept(detail, promptDisplayText) {
    cancelAllAnimationLoops();
    state.activeDetail = detail;
    state.activeSlug = detail.slug;
    rememberLocalSlug(detail.slug);
    state.chatHistory = Array.isArray(detail.chat_history) ? detail.chat_history : [];
    state.flippedCards = new Set();
    state.cueFilter = "all";
    showError("");

    if (state.activeWorkspace !== "chat") {
      switchWorkspace("chat");
    }

    if (detail.gemini_status) applyStatusPayload(detail.gemini_status);

    const concept = detail.concept;
    const storyboard = concept.motion_storyboard || {};

    el.welcomeScreen.classList.add("hidden");
    el.chatThread.classList.remove("hidden");
    el.generatingTurn.classList.add("hidden");
    el.assistantTurn.classList.remove("hidden");

    const initialUserTurn = state.chatHistory.find((t) => t.role === "user" && t.is_initial_concept);
    const initialAssistantTurn = state.chatHistory.find((t) => t.role === "assistant" && t.is_initial_concept);

    setUserBubbleContent(
      el.userPromptBubble,
      promptDisplayText || (initialUserTurn && initialUserTurn.text) || concept.topic_title || detail.slug,
      initialUserTurn && initialUserTurn.attachments
    );

    const defaultThinking =
      (initialAssistantTurn && initialAssistantTurn.thinking_summary) ||
      `Loaded saved RF bundle "${concept.topic_title}" (engine: ${storyboard.engine_type || "rf_engine"}). Heavy artifacts build on demand.`;
    el.initialThinkingSlot.innerHTML = renderThinkingDrawerHtml(
      defaultThinking,
      (initialAssistantTurn && initialAssistantTurn.ai_mode) || "offline_fallback",
      (initialAssistantTurn && initialAssistantTurn.model) || ""
    );
    wireThinkingDrawerLabels(el.initialThinkingSlot);

    if (initialAssistantTurn && initialAssistantTurn.text) {
      el.initialDeepMarkdown.innerHTML = renderMarkdownToHtml(initialAssistantTurn.text);
      el.initialDeepMarkdown.classList.remove("hidden");
    } else {
      el.initialDeepMarkdown.innerHTML = "";
      el.initialDeepMarkdown.classList.add("hidden");
    }

    const citesHtml = renderCitationsHtml(initialAssistantTurn && initialAssistantTurn.citations);
    el.initialCitationsSlot.innerHTML = citesHtml;
    el.initialCitationsSlot.classList.toggle("hidden", !citesHtml);

    const initialDls = (initialAssistantTurn && initialAssistantTurn.generated_downloads) || [];
    if (initialDls.length > 0) {
      el.initialDownloadCards.innerHTML = renderDownloadCardsHtml(initialDls);
      el.initialDownloadCards.classList.remove("hidden");
    } else {
      el.initialDownloadCards.innerHTML = "";
      el.initialDownloadCards.classList.add("hidden");
    }

    el.responseTitle.textContent = concept.topic_title || detail.slug;
    el.responseMeta.innerHTML = `
      <span class="meta-pill">${escapeHtml(formatDomain(concept.domain_category))}</span>
      <span class="meta-pill">${escapeHtml(formatDifficulty(concept.difficulty_level))}</span>
      <span class="meta-pill mono">${escapeHtml(storyboard.engine_type || "rf_engine")}</span>
    `;

    renderIntuitionSection(detail);
    renderMathSection(detail);
    renderHfssSection(detail);
    renderCueCardsSection(detail);
    renderFollowupTurns(state.chatHistory);

    if (detail.motion_url) {
      state.motionPausedByShell = false;
      el.canvasPopoutLink.href = detail.motion_url;
      el.canvasPopoutLink.classList.remove("disabled");
      el.canvasPopoutLink.removeAttribute("aria-disabled");
      el.motionFrame.classList.add("frame-loading");
      el.motionFrame.src = "about:blank";
      el.motionFrame.src = detail.motion_url;
      el.motionEmptyState.classList.add("hidden");
      el.motionFrame.classList.remove("hidden");
    } else {
      clearMotionFrame();
    }

    syncAllExportToolbars();
    setCanvasOpen(window.innerWidth >= 1024, "motion");
    renderRecentList();

    el.sectionNav.querySelectorAll(".sec-pill").forEach((pill, i) => {
      pill.classList.toggle("active", i === 0);
    });
    el.chatScroll.scrollTop = 0;
  }

  // ---------------------------------------------------------------------------
  // API Calls (Fast Chat First + Multi-Turn Follow-Ups + Dual AI Routing)
  // ---------------------------------------------------------------------------
  function updateAuthProfileUi() {
    const user = state.authUser;
    const isLoggedIn = Boolean(user && user.email);
    if (el.headerAuthBtn) el.headerAuthBtn.classList.toggle("hidden", isLoggedIn);
    if (el.headerUserChip) el.headerUserChip.classList.toggle("hidden", !isLoggedIn);
    if (el.sidebarProfileCard) el.sidebarProfileCard.classList.toggle("hidden", !isLoggedIn);
    if (!isLoggedIn) return;

    const fullName = String(user.full_name || user.email || "User").trim();
    const initial = fullName.charAt(0).toUpperCase() || "U";
    if (el.headerUserAvatar) el.headerUserAvatar.textContent = initial;
    if (el.headerUserName) el.headerUserName.textContent = fullName.split(" ")[0];
    if (el.sidebarProfileAvatar) el.sidebarProfileAvatar.textContent = initial;
    if (el.sidebarProfileName) el.sidebarProfileName.textContent = fullName;
    if (el.sidebarProfileEmail) el.sidebarProfileEmail.textContent = user.email || "";

    if (el.sidebarProfileTierBadge) {
      if (state.activeTier === "pro") {
        const pa = state.proAccess || {};
        const isProv = Boolean(pa.provisional || pa.is_provisional);
        const daysLeft = pa.days_remaining;
        el.sidebarProfileTierBadge.textContent = isProv
          ? "Pro (24h)"
          : daysLeft !== undefined && daysLeft !== null
          ? `Pro · ${daysLeft}d left`
          : "Pro";
        el.sidebarProfileTierBadge.classList.add("pro-active");
      } else {
        el.sidebarProfileTierBadge.textContent = "Free";
        el.sidebarProfileTierBadge.classList.remove("pro-active");
      }
    }
  }

  function applyAuthMePayload(data) {
    if (!data || typeof data !== "object") return;
    state.authInfo = data;
    state.authUser = data.authenticated && data.user ? data.user : null;

    if (data.plan_tier === "pro") {
      state.activeTier = "pro";
      state.proAccess = data.pro_access || {
        code: data.pro_code,
        email: (data.user && data.user.email) || state.proEmail,
        expires_at: data.pro_expires_at,
        days_remaining: data.days_left,
        hours_remaining: data.hours_left,
        provisional: Boolean(data.is_provisional),
        is_provisional: Boolean(data.is_provisional),
      };
      if (data.pro_code || (data.user && data.user.email)) {
        saveProCode(
          data.pro_code || state.proCode,
          (data.user && data.user.email) || state.proEmail,
          { provisional: Boolean(data.is_provisional) }
        );
      }
    }
    updateTierPillsUi();
    updateAuthProfileUi();
    renderRedeemStripNote();
  }

  async function fetchAuthMe() {
    try {
      const resp = await apiFetch("/api/auth/me");
      if (!resp.ok) return null;
      const data = await resp.json();
      applyAuthMePayload(data);
      return data;
    } catch (_err) {
      return null;
    }
  }

  function setAuthModalMode(mode) {
    state.authMode = mode === "register" ? "register" : "login";
    const isReg = state.authMode === "register";
    if (el.authModal) {
      el.authModal.querySelectorAll(".auth-tab").forEach((btn) => {
        const active = btn.getAttribute("data-auth-mode") === state.authMode;
        btn.classList.toggle("active", active);
        btn.setAttribute("aria-selected", active ? "true" : "false");
      });
    }
    if (el.authModalTitle) {
      el.authModalTitle.textContent = isReg ? "Create Your AetherOwl Account" : "Sign In to AetherOwl";
    }
    if (el.authNameGroup) el.authNameGroup.classList.toggle("hidden", !isReg);
    if (el.authNameInput) el.authNameInput.required = isReg;
    if (el.authPasswordInput) {
      el.authPasswordInput.setAttribute("autocomplete", isReg ? "new-password" : "current-password");
    }
    if (el.authSubmitBtn) el.authSubmitBtn.textContent = isReg ? "Create Account" : "Sign In";
    if (el.authErrorBox) el.authErrorBox.classList.add("hidden");
  }

  function openAuthModal(mode, opts) {
    const options = opts || {};
    state.pendingUpgradePlanAfterAuth = options.afterAuthPlan || null;
    setAuthModalMode(mode || "login");
    if (el.authModalSub) {
      el.authModalSub.textContent =
        options.subtitle ||
        "For RF engineers, researchers, and students — your Pro plan, Projects, Custom Skills & Recent Chats stay linked to your email across devices and restarts.";
    }
    if (el.authSkipToUpiBtn) {
      el.authSkipToUpiBtn.classList.toggle("hidden", !state.pendingUpgradePlanAfterAuth);
    }
    if (el.authModal) el.authModal.classList.remove("hidden");
    if (state.authMode === "register" && el.authNameInput) el.authNameInput.focus();
    else if (el.authEmailInput) el.authEmailInput.focus();
  }

  function closeAuthModal() {
    if (el.authModal) el.authModal.classList.add("hidden");
    if (el.authErrorBox) el.authErrorBox.classList.add("hidden");
  }

  async function signOutUser() {
    try {
      await apiFetch("/api/auth/logout", { method: "POST" });
    } catch (_err) {
      // Ignore
    }
    state.authUser = null;
    state.authInfo = null;
    saveProCode("", "", { clearEmail: true });
    state.activeTier = "free";
    state.proAccess = null;
    updateAuthProfileUi();
    updateTierPillsUi();
    await fetchBillingStatus();
    await fetchStatus();
    fetchSuperModels();
    fetchSkills();
    showToast("Signed out cleanly.", "info");
  }

  async function fetchBillingStatus() {
    try {
      const params = new URLSearchParams();
      if (state.proCode) params.set("code", state.proCode);
      if (state.proEmail) params.set("email", state.proEmail);
      const qs = params.toString() ? `?${params.toString()}` : "";
      const resp = await apiFetch(`/api/billing/status${qs}`);
      if (resp.ok) {
        const billing = await resp.json();
        applyBillingStatusPayload(billing);
        return billing;
      }
    } catch (_err) {
      // Non-fatal
    }
    return null;
  }

  async function fetchStatus() {
    try {
      const qs = `?provider=${encodeURIComponent(state.aiProvider)}&model=${encodeURIComponent(state.aiModel)}`;
      const resp = await apiFetch(`/api/status${qs}`);
      if (resp.ok) {
        const status = await resp.json();
        applyStatusPayload(status);
      }
    } catch (_err) {
      // Non-fatal
    }
  }

  async function fetchRecentTopics() {
    const resp = await apiFetch("/api/topics");
    if (!resp.ok) throw new Error(`Failed to fetch topics (${resp.status})`);
    const data = await resp.json();
    state.topics = Array.isArray(data.topics) ? data.topics : [];
    state.presets = Array.isArray(data.presets) ? data.presets : [];
    if (data.gemini_status) applyStatusPayload(data.gemini_status);
    renderRecentList();
    return data;
  }

  async function loadSavedTopic(slug) {
    if (state.generating) return;
    showError("");
    try {
      const resp = await apiFetch(`/api/topics/${encodeURIComponent(slug)}`);
      if (!resp.ok) throw new Error(`Unable to load concept (${resp.status})`);
      const detail = await resp.json();
      renderActiveConcept(detail);
    } catch (err) {
      showError(err.message || "Failed to load saved concept.");
    }
  }

  async function submitMessage(rawMessage, displayLabel, forceNewConcept) {
    const rawTrimmed = (rawMessage || "").trim();
    const queuedFiles = forceNewConcept ? [] : state.pendingFiles.slice();
    const hasFiles = queuedFiles.length > 0;
    if ((!rawTrimmed && !hasFiles) || state.generating) return;

    const msg =
      rawTrimmed ||
      "Analyze the attached file(s) step-by-step and point out any RF, circuit, or code insights and fixes.";

    if (state.aiMode === "pro_skills" && !hasFiles) {
      await submitProSkill(msg);
      return;
    }

    const isFollowup = Boolean(state.activeSlug) && !forceNewConcept;
    if (!isFollowup && msg.length < 2 && !hasFiles) return;

    if (!isFollowup && !hasFiles && state.aiMode === "fast") {
      const lower = msg.toLowerCase();
      const wantsFile = /\b(pdf|docx|word|video|mp4|gif|anki|csv)\b/i.test(lower);
      const existing = !wantsFile && state.topics.find(
        (t) => t.topic_title.toLowerCase() === lower || t.slug === lower
      );
      if (existing) {
        el.promptInput.value = "";
        autoResizePromptInput();
        updateSendButtonState();
        await loadSavedTopic(existing.slug);
        return;
      }
    }

    const pendingPreviewMeta = queuedFiles.map((item) => ({
      filename: item.name,
      kind: item.isImage ? "image" : "file",
      isImage: item.isImage,
      size: item.size,
      previewUrl: item.previewUrl,
    }));

    if (hasFiles) {
      clearPendingFiles(false);
    }

    if (isFollowup) {
      const pendingBubbleWrap = document.createElement("div");
      pendingBubbleWrap.className = "user-turn pending-user-turn";
      const pendingBubble = document.createElement("div");
      pendingBubble.className = "user-bubble";
      setUserBubbleContent(pendingBubble, displayLabel || msg, pendingPreviewMeta);
      pendingBubbleWrap.appendChild(pendingBubble);
      el.followupTurns.appendChild(pendingBubbleWrap);
    }
    startProgressIndicator(displayLabel || msg, isFollowup, pendingPreviewMeta);
    el.promptInput.value = "";
    autoResizePromptInput();
    updateSendButtonState();

    const revokeQueuedBlobUrls = () => {
      queuedFiles.forEach((item) => {
        if (item.previewUrl && item.previewUrl.startsWith("blob:")) {
          try {
            URL.revokeObjectURL(item.previewUrl);
          } catch (_err) {
            // Ignore
          }
        }
      });
    };

    try {
      let resp;
      if (hasFiles) {
        const formData = new FormData();
        formData.append("message", msg);
        if (isFollowup && state.activeSlug) formData.append("slug", state.activeSlug);
        formData.append("mode", state.aiMode);
        formData.append("provider", state.aiProvider);
        formData.append("model", state.aiModel);
        if (state.activeProjectId) formData.append("project_id", state.activeProjectId);
        queuedFiles.forEach((item) => {
          formData.append("files", item.file, item.name);
        });
        resp = await apiFetch("/api/chat/upload", {
          method: "POST",
          body: formData,
        });
      } else {
        resp = await apiFetch("/api/chat", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            message: msg,
            slug: isFollowup ? state.activeSlug : null,
            mode: state.aiMode,
            provider: state.aiProvider,
            model: state.aiModel,
            project_id: state.activeProjectId || null,
          }),
        });
      }
      const payload = await resp.json().catch(() => ({}));
      if ((resp.status === 402 || resp.status === 429) && payload.upgrade_required) {
        stopProgressIndicator();
        revokeQueuedBlobUrls();
        el.followupTurns.querySelectorAll(".pending-user-turn").forEach((n) => n.remove());
        openPlansModal(payload.detail);
        return;
      }
      if (!resp.ok) {
        throw new Error(payload.detail || `Request failed (${resp.status})`);
      }

      if (payload.gemini_status) applyStatusPayload(payload.gemini_status);
      if (payload.quota) applyStatusPayload({ quota: payload.quota });
      setProgressStage(2);

      if (!isFollowup) {
        await fetchRecentTopics();
        stopProgressIndicator();
        if (payload.topic) {
          renderActiveConcept(payload.topic, displayLabel || msg);
        } else if (payload.slug) {
          await loadSavedTopic(payload.slug);
        }
        surfaceAiErrorIfAny(payload);
      } else {
        stopProgressIndicator();
        state.chatHistory = Array.isArray(payload.chat_history) ? payload.chat_history : state.chatHistory;
        if (state.activeDetail && payload.downloads) {
          state.activeDetail.downloads = payload.downloads;
        }
        renderFollowupTurns(state.chatHistory);
        syncAllExportToolbars();
        el.chatScroll.scrollTop = el.chatScroll.scrollHeight;
        surfaceAiErrorIfAny(payload);
      }

      revokeQueuedBlobUrls();

      if (payload.touchstone_analysis) {
        renderTouchstoneAnalysis(payload.touchstone_analysis);
        showToast(
          `Touchstone ${payload.touchstone_analysis.filename} (${payload.touchstone_analysis.n_ports}-Port) loaded into live Smith Chart.`,
          "success"
        );
      }

      if (state.activeProjectId) {
        fetchProjects();
      }

      if (Array.isArray(payload.generated_downloads) && payload.generated_downloads.length > 0) {
        const labels = payload.generated_downloads.map((d) => d.label).join(", ");
        showToast(`Built ${labels} — ready to download in chat.`, "success");
      }
    } catch (err) {
      stopProgressIndicator();
      revokeQueuedBlobUrls();
      el.followupTurns.querySelectorAll(".pending-user-turn").forEach((n) => n.remove());
      showError(err.message || "Request failed.");
      if (state.activeDetail) {
        el.assistantTurn.classList.remove("hidden");
      } else {
        el.chatThread.classList.add("hidden");
        el.welcomeScreen.classList.remove("hidden");
      }
    }
  }

  // ---------------------------------------------------------------------------
  // Event Binding & Boot
  // ---------------------------------------------------------------------------
  function bindEvents() {
    el.sidebarToggleBtn.addEventListener("click", () => {
      if (isNarrowScreen()) closeMobileSidebar();
      else setSidebarCollapsed(!state.sidebarCollapsed);
    });

    el.mobileMenuBtn.addEventListener("click", openMobileSidebar);
    el.sidebarBackdrop.addEventListener("click", closeMobileSidebar);

    el.newConceptBtn.addEventListener("click", () => {
      closeMobileSidebar();
      showWelcomeScreen();
    });

    if (el.sidebarNav) {
      el.sidebarNav.querySelectorAll(".nav-item").forEach((btn) => {
        btn.addEventListener("click", () => {
          switchWorkspace(btn.getAttribute("data-workspace") || "chat");
        });
      });
    }

    el.themeToggleBtn.addEventListener("click", () => {
      applyTheme(state.theme === "dark" ? "light" : "dark");
    });

    if (el.dsThemeToggleBtn) {
      el.dsThemeToggleBtn.addEventListener("click", () => {
        applyTheme(state.theme === "dark" ? "light" : "dark");
      });
    }

    if (el.dsDemoPrimaryBtn) {
      el.dsDemoPrimaryBtn.addEventListener("click", () => {
        showToast("Obsidian & Luminous Gold primary button state active.", "success");
      });
    }
    if (el.dsDemoSecondaryBtn) {
      el.dsDemoSecondaryBtn.addEventListener("click", () => {
        showToast("Secondary pill button clicked.", "info");
      });
    }

    el.dismissApiNoticeBtn.addEventListener("click", () => {
      state.noticeDismissed = true;
      el.apiFallbackBanner.classList.add("hidden");
    });

    if (el.dismissErrorBannerBtn) {
      el.dismissErrorBannerBtn.addEventListener("click", () => showError(""));
    }
    if (el.errorBannerByokBtn) {
      el.errorBannerByokBtn.addEventListener("click", () => {
        syncByokUi();
        el.byokModal.classList.remove("hidden");
      });
    }

    el.dismissMobileBannerBtn.addEventListener("click", () => {
      state.mobileBannerDismissed = true;
      updateMobileDesktopBanner();
    });

    // Dual AI Brain Model Selector
    document.querySelectorAll(".model-provider-pill").forEach((pill) => {
      pill.addEventListener("click", async () => {
        const prov = pill.getAttribute("data-provider") || "gemini";
        const models = getModelsForProvider(prov);
        const defaultModel = prov === "openai" ? "gpt-4o-mini" : models[0];
        saveModelSelection(prov, defaultModel);
        await fetchStatus();
        showToast(
          `AI provider set to ${prov === "openai" ? "ChatGPT" : "Gemini"} (${state.aiModel}).`,
          "info"
        );
      });
    });

    if (el.modelSelectDropdown) {
      el.modelSelectDropdown.addEventListener("change", async () => {
        saveModelSelection(state.aiProvider, el.modelSelectDropdown.value);
        await fetchStatus();
      });
    }

    // Projects Modal & Actions
    if (el.newProjectBtn) {
      el.newProjectBtn.addEventListener("click", () => openProjectModal(null, false));
    }
    if (el.closeProjectModalBtn) el.closeProjectModalBtn.addEventListener("click", closeProjectModal);
    if (el.cancelProjectModalBtn) el.cancelProjectModalBtn.addEventListener("click", closeProjectModal);
    if (el.projectModal) {
      el.projectModal.addEventListener("click", (evt) => {
        if (evt.target === el.projectModal) closeProjectModal();
      });
    }
    if (el.projectForm) {
      el.projectForm.addEventListener("submit", async (evt) => {
        evt.preventDefault();
        const editId = el.projectIdInput.value.trim();
        const payload = {
          name: el.projectNameInput.value.trim(),
          description: el.projectDescInput.value.trim(),
          substrate: el.projectSubstrateInput.value.trim() || "Rogers RO4350B",
          target_band: el.projectBandInput.value.trim() || "3.5 GHz (5G n78)",
          solver: el.projectSolverInput.value.trim() || "Ansys HFSS",
          instructions: el.projectInstructionsInput.value.trim(),
        };
        if (!payload.name) {
          showToast("Please enter a project name.", "error");
          return;
        }
        el.saveProjectBtn.disabled = true;
        try {
          const url = editId ? `/api/projects/${encodeURIComponent(editId)}` : "/api/projects";
          const method = editId ? "PUT" : "POST";
          const resp = await apiFetch(url, {
            method,
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify(payload),
          });
          const data = await resp.json().catch(() => ({}));
          if (!resp.ok) throw new Error(data.detail || "Could not save project");
          closeProjectModal();
          if (!editId && data.id) {
            persistActiveProjectId(data.id);
          }
          await fetchProjects();
          if (editId && state.inspectedProjectId === editId) {
            inspectProjectById(editId);
          }
          showToast(editId ? "Project updated." : `Created project "${data.name}".`, "success");
        } catch (err) {
          showToast(err.message || "Failed to save project.", "error");
        } finally {
          el.saveProjectBtn.disabled = false;
        }
      });
    }

    // Custom Skill Builder Modal
    if (el.addCustomSkillBtn) {
      el.addCustomSkillBtn.addEventListener("click", () => openSkillBuilderModal(null));
    }
    if (el.closeSkillModalBtn) el.closeSkillModalBtn.addEventListener("click", closeSkillBuilderModal);
    if (el.cancelSkillModalBtn) el.cancelSkillModalBtn.addEventListener("click", closeSkillBuilderModal);
    if (el.skillBuilderModal) {
      el.skillBuilderModal.addEventListener("click", (evt) => {
        if (evt.target === el.skillBuilderModal) closeSkillBuilderModal();
      });
    }
    if (el.skillBuilderForm) {
      el.skillBuilderForm.addEventListener("submit", async (evt) => {
        evt.preventDefault();
        const editId = el.skillEditIdInput.value.trim();
        const keywords = el.skillKeywordsInput.value
          .split(/[,\n;]+/)
          .map((s) => s.trim())
          .filter(Boolean);
        const payload = {
          name: el.skillNameInput.value.trim(),
          description: el.skillDescInput.value.trim(),
          trigger_keywords: keywords,
          system_instructions: el.skillInstructionsInput.value.trim(),
          enabled: Boolean(el.skillEnabledInput.checked),
        };
        if (!payload.name || !payload.system_instructions) {
          showToast("Skill Name and System Instructions are required.", "error");
          return;
        }
        el.saveSkillBtn.disabled = true;
        try {
          const url = editId
            ? `/api/skills/custom/${encodeURIComponent(editId)}`
            : "/api/skills/custom";
          const method = editId ? "PUT" : "POST";
          const resp = await apiFetch(url, {
            method,
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify(payload),
          });
          const data = await resp.json().catch(() => ({}));
          if (!resp.ok) throw new Error(data.detail || "Could not save custom skill");
          closeSkillBuilderModal();
          await fetchSkills();
          showToast(editId ? "Custom skill updated." : `Created custom skill "${data.name}".`, "success");
        } catch (err) {
          showToast(err.message || "Failed to save custom skill.", "error");
        } finally {
          el.saveSkillBtn.disabled = false;
        }
      });
    }

    if (el.refreshPluginsBtn) {
      el.refreshPluginsBtn.addEventListener("click", () => {
        fetchPlugins();
        showToast("Refreshed plugin & connector status.", "info");
      });
    }

    el.plansBtn.addEventListener("click", () => {
      closeMobileSidebar();
      openPlansModal();
    });
    el.headerPlansBtn.addEventListener("click", () => openPlansModal());

    if (el.headerAuthBtn) {
      el.headerAuthBtn.addEventListener("click", () => openAuthModal("login"));
    }
    if (el.headerUserChip) {
      el.headerUserChip.addEventListener("click", () => openPlansModal());
    }
    if (el.sidebarSignOutBtn) {
      el.sidebarSignOutBtn.addEventListener("click", () => signOutUser());
    }
    if (el.closeAuthModalBtn) el.closeAuthModalBtn.addEventListener("click", closeAuthModal);
    if (el.cancelAuthModalBtn) el.cancelAuthModalBtn.addEventListener("click", closeAuthModal);
    if (el.authModal) {
      el.authModal.addEventListener("click", (evt) => {
        if (evt.target === el.authModal) closeAuthModal();
      });
      el.authModal.querySelectorAll(".auth-tab").forEach((tab) => {
        tab.addEventListener("click", () => {
          setAuthModalMode(tab.getAttribute("data-auth-mode") || "login");
        });
      });
    }
    if (el.authSkipToUpiBtn) {
      el.authSkipToUpiBtn.addEventListener("click", () => {
        const plan = state.pendingUpgradePlanAfterAuth || state.proPlanOption;
        state.pendingUpgradePlanAfterAuth = null;
        closeAuthModal();
        openUpiPaymentFlow(plan);
      });
    }
    if (el.authForm) {
      el.authForm.addEventListener("submit", async (evt) => {
        evt.preventDefault();
        const isReg = state.authMode === "register";
        const endpoint = isReg ? "/api/auth/register" : "/api/auth/login";
        const bodyObj = isReg
          ? {
              full_name: el.authNameInput ? el.authNameInput.value.trim() : "",
              email: el.authEmailInput ? el.authEmailInput.value.trim() : "",
              password: el.authPasswordInput ? el.authPasswordInput.value : "",
            }
          : {
              email: el.authEmailInput ? el.authEmailInput.value.trim() : "",
              password: el.authPasswordInput ? el.authPasswordInput.value : "",
            };
        if (el.authSubmitBtn) {
          el.authSubmitBtn.disabled = true;
          el.authSubmitBtn.textContent = isReg ? "Creating..." : "Signing in...";
        }
        if (el.authErrorBox) el.authErrorBox.classList.add("hidden");
        try {
          const resp = await apiFetch(endpoint, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify(bodyObj),
          });
          const data = await resp.json().catch(() => ({}));
          if (!resp.ok) {
            throw new Error(data.detail || "Authentication failed.");
          }
          if (el.authPasswordInput) el.authPasswordInput.value = "";
          applyAuthMePayload(data);
          await fetchBillingStatus();
          await fetchStatus();
          fetchSuperModels();
          fetchSkills();
          if (!el.plansModal.classList.contains("hidden")) renderPlansModal();

          const resumePlan = state.pendingUpgradePlanAfterAuth;
          state.pendingUpgradePlanAfterAuth = null;
          closeAuthModal();
          showToast(
            isReg ? `Welcome, ${(data.user && data.user.full_name) || "Engineer"}!` : "Signed in cleanly!",
            "success"
          );
          if (resumePlan) {
            openUpiPaymentFlow(resumePlan);
          }
        } catch (err) {
          if (el.authErrorBox) {
            el.authErrorBox.textContent = err.message || "Authentication failed.";
            el.authErrorBox.classList.remove("hidden");
          }
        } finally {
          if (el.authSubmitBtn) {
            el.authSubmitBtn.disabled = false;
            el.authSubmitBtn.textContent = isReg ? "Create Account" : "Sign In";
          }
        }
      });
    }
    el.closePlansModalBtn.addEventListener("click", closePlansModal);
    el.plansModal.addEventListener("click", (evt) => {
      if (evt.target === el.plansModal) closePlansModal();
    });

    el.devTierSelect.addEventListener("change", () => {
      switchDevTier(el.devTierSelect.value);
    });

    el.upiBackBtn.addEventListener("click", () => {
      el.upiPaymentSection.classList.add("hidden");
      el.plansGrid.classList.remove("hidden");
    });

    el.copyUpiIdBtn.addEventListener("click", async () => {
      if (!state.ownerUpiId) return;
      await copyTextToClipboard(state.ownerUpiId);
      showToast(`Copied UPI ID: ${state.ownerUpiId}`, "success");
    });

    el.upiEmailInput.addEventListener("input", updateEmailHint);

    if (el.upiCollegeInput) {
      el.upiCollegeInput.addEventListener("input", scheduleCollegeSearch);
      el.upiCollegeInput.addEventListener("focus", () => {
        if (el.upiCollegeInput.value.trim().length >= 2) {
          scheduleCollegeSearch();
        }
      });
      el.upiCollegeInput.addEventListener("blur", () => {
        window.setTimeout(hideCollegeAutocomplete, 160);
      });
    }

    if (el.proExpiryRenewBtn) {
      el.proExpiryRenewBtn.addEventListener("click", () => {
        openPlansModal("Renew your 90-day Pro Plan via Direct UPI (₹299 Standard / ₹49 Student) for instant 24h provisional unlock.");
      });
    }

    if (el.dismissProExpiryBtn) {
      el.dismissProExpiryBtn.addEventListener("click", hideProExpiryBanner);
    }

    if (el.restoreProForm) {
      el.restoreProForm.addEventListener("submit", async (evt) => {
        evt.preventDefault();
        const identifier = el.restoreProInput ? el.restoreProInput.value.trim() : "";
        if (!identifier) {
          showToast("Enter your paid email address or RFPRO-XXXX-XXXX code.", "error");
          return;
        }
        if (el.restoreProBtn) {
          el.restoreProBtn.disabled = true;
          el.restoreProBtn.textContent = "Restoring...";
        }
        el.checkoutStatusBox.classList.add("hidden");
        try {
          const resp = await apiFetch("/api/billing/restore", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ identifier }),
          });
          const data = await resp.json().catch(() => ({}));
          if (!resp.ok) {
            throw new Error(data.detail || "No active Pro plan found for that email or code.");
          }
          if (data.restored) {
            const restoredCode = String(data.code || "").trim().toUpperCase();
            const restoredEmail = String(data.email || (identifier.includes("@") ? identifier : "")).trim().toLowerCase();
            saveProCode(restoredCode, restoredEmail, { provisional: Boolean(data.is_provisional) });
            if (el.restoreProInput) el.restoreProInput.value = "";
            await fetchAuthMe();
    await fetchBillingStatus();
            await fetchStatus();
            fetchSuperModels();
            fetchSkills();
            renderPlansModal();
            showToast(data.message || "Pro plan restored on this device!", "success");
            closePlansModal();
          } else if (data.status === "expired") {
            const expMsg =
              data.expired_message ||
              (data.expired_on
                ? `Your 90-day Pro plan expired on ${data.expired_on} — Renew`
                : "Your 90-day Pro plan has expired — Renew below.");
            el.checkoutStatusBox.textContent = expMsg;
            el.checkoutStatusBox.classList.remove("hidden");
            showToast(expMsg, "info");
          } else {
            const msg = data.detail || data.message || "Could not restore Pro plan.";
            el.checkoutStatusBox.textContent = msg;
            el.checkoutStatusBox.classList.remove("hidden");
            showToast(msg, "error");
          }
        } catch (err) {
          const msg = err.message || "Could not restore Pro plan.";
          el.checkoutStatusBox.textContent = msg;
          el.checkoutStatusBox.classList.remove("hidden");
          showToast(msg, "error");
        } finally {
          if (el.restoreProBtn) {
            el.restoreProBtn.disabled = false;
            el.restoreProBtn.textContent = "Restore Pro";
          }
        }
      });
    }

    el.upiPaymentForm.addEventListener("submit", async (evt) => {
      evt.preventDefault();
      const email = el.upiEmailInput.value.trim();
      const utr = el.upiUtrInput.value.replace(/\s+/g, "");
      const collegeName = el.upiCollegeInput ? el.upiCollegeInput.value.trim() : "";
      if (!/^\d{12}$/.test(utr)) {
        showToast("Please enter a valid 12-digit UPI UTR / Transaction Reference ID.", "error");
        return;
      }

      const isStudent = state.proPlanOption === "student";
      const file = el.upiProofInput.files && el.upiProofInput.files[0];
      if (isStudent && !file) {
        showToast("Please upload your College ID Card or Fee Receipt (.jpg, .png, or .pdf).", "error");
        return;
      }
      if (file && file.size > 5 * 1024 * 1024) {
        showToast("Proof file must be 5 MB or smaller.", "error");
        return;
      }

      const formData = new FormData();
      formData.append("plan_type", state.proPlanOption);
      formData.append("email", email);
      formData.append("utr", utr);
      if (isStudent && collegeName) formData.append("college_name", collegeName);
      if (file) formData.append("proof", file, file.name);

      el.upiSubmitBtn.disabled = true;
      el.upiSubmitBtn.textContent = "Submitting...";
      try {
        const resp = await fetch("/api/billing/submit-payment", {
          method: "POST",
          headers: buildRequestHeaders(),
          body: formData,
        });
        const data = await resp.json().catch(() => ({}));
        if (!resp.ok) throw new Error(data.detail || "Submission failed");

        el.upiPaymentForm.reset();
        hideCollegeAutocomplete();
        el.upiPaymentSection.classList.add("hidden");
        el.plansGrid.classList.remove("hidden");
        const provCode = data.provisional_code || data.access_code || "";
        if (provCode) {
          saveProCode(provCode, email, { provisional: true });
          await fetchAuthMe();
    await fetchBillingStatus();
          await fetchStatus();
          fetchSuperModels();
          fetchSkills();
          renderPlansModal();
        } else if (email) {
          saveProCode(state.proCode, email, { provisional: true });
        }
        el.checkoutStatusBox.innerHTML = `
          <strong>Submission ${escapeHtml(data.submission_id)} received!</strong>
          (${escapeHtml(data.plan_type === "student" ? "Student ₹49" : "Standard ₹299")} &middot; UTR <code>${escapeHtml(data.utr)}</code>)<br>
          ${escapeHtml(data.message)}
          ${provCode ? `<br>Provisional code: <code>${escapeHtml(provCode)}</code> (24h)` : ""}
        `;
        el.checkoutStatusBox.classList.remove("hidden");
        showToast(
          provCode ? "Pro is unlocked right now (24h provisional)!" : "Payment verification submitted!",
          "success"
        );
      } catch (err) {
        showToast(err.message || "Could not submit payment verification.", "error");
      } finally {
        el.upiSubmitBtn.disabled = false;
        el.upiSubmitBtn.textContent = "Submit Payment for Verification";
      }
    });

    el.redeemCodeForm.addEventListener("submit", async (evt) => {
      evt.preventDefault();
      const rawCode = el.redeemCodeInput.value.trim().toUpperCase();
      if (!rawCode) return;
      el.redeemCodeBtn.disabled = true;
      try {
        const resp = await apiFetch("/api/billing/redeem", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ code: rawCode }),
        });
        const data = await resp.json().catch(() => ({}));
        if (!resp.ok) throw new Error(data.detail || "Invalid Pro Access Code");
        saveProCode(data.code, data.email || state.proEmail, {
          provisional: Boolean(data.is_provisional || data.provisional),
        });
        el.redeemCodeInput.value = "";
        await fetchAuthMe();
    await fetchBillingStatus();
        await fetchStatus();
        fetchSuperModels();
        fetchSkills();
        renderPlansModal();
        showToast(data.message || "Pro Plan unlocked for 90 days!", "success");
        closePlansModal();
      } catch (err) {
        showToast(err.message || "Could not redeem access code.", "error");
      } finally {
        el.redeemCodeBtn.disabled = false;
      }
    });

    el.byokSettingsBtn.addEventListener("click", () => {
      closeMobileSidebar();
      syncByokUi();
      el.byokModal.classList.remove("hidden");
    });
    el.closeByokModalBtn.addEventListener("click", () => el.byokModal.classList.add("hidden"));
    el.byokModal.addEventListener("click", (evt) => {
      if (evt.target === el.byokModal) el.byokModal.classList.add("hidden");
    });
    el.byokForm.addEventListener("submit", async (evt) => {
      evt.preventDefault();
      saveByokKeys({
        gemini: el.byokGeminiInput.value,
        openai: el.byokOpenAIInput ? el.byokOpenAIInput.value : "",
        groq: el.byokGroqInput.value,
        openrouter: el.byokOpenRouterInput.value,
      });
      el.byokModal.classList.add("hidden");
      showError("");
      await fetchStatus();
      showToast("API keys saved in browser localStorage.", "success");
    });
    el.clearByokBtn.addEventListener("click", async () => {
      saveByokKeys({ gemini: "", openai: "", groq: "", openrouter: "" });
      showError("");
      await fetchStatus();
      showToast("Cleared browser BYOK API keys.", "info");
    });

    document.querySelectorAll(".mode-pill").forEach((pill) => {
      pill.addEventListener("click", () => {
        setAiModeUi(pill.getAttribute("data-mode") || "fast");
      });
    });

    el.attachTouchstoneBtn.addEventListener("click", () => el.touchstoneFileInput.click());
    el.touchstoneFileInput.addEventListener("change", () => {
      const files = el.touchstoneFileInput.files;
      if (files && files.length > 0) {
        addPendingFiles(files);
        el.promptInput.focus();
      }
      el.touchstoneFileInput.value = "";
    });

    // Drag-and-Drop onto Chat Area
    if (el.chatPane) {
      let dragDepth = 0;
      const hasFileTransfer = (evt) => {
        const dt = evt.dataTransfer;
        if (!dt || !dt.types) return false;
        return Array.from(dt.types).includes("Files");
      };
      const showDropOverlay = (visible) => {
        if (el.chatDropOverlay) {
          el.chatDropOverlay.classList.toggle("hidden", !visible);
        }
      };

      el.chatPane.addEventListener("dragenter", (evt) => {
        if (state.activeWorkspace !== "chat" || !hasFileTransfer(evt)) return;
        evt.preventDefault();
        dragDepth += 1;
        showDropOverlay(true);
      });

      el.chatPane.addEventListener("dragover", (evt) => {
        if (state.activeWorkspace !== "chat" || !hasFileTransfer(evt)) return;
        evt.preventDefault();
        if (evt.dataTransfer) evt.dataTransfer.dropEffect = "copy";
      });

      el.chatPane.addEventListener("dragleave", (evt) => {
        if (state.activeWorkspace !== "chat" || !hasFileTransfer(evt)) return;
        dragDepth = Math.max(0, dragDepth - 1);
        if (dragDepth === 0) showDropOverlay(false);
      });

      el.chatPane.addEventListener("drop", (evt) => {
        if (state.activeWorkspace !== "chat" || !hasFileTransfer(evt)) return;
        evt.preventDefault();
        dragDepth = 0;
        showDropOverlay(false);
        const dropped = evt.dataTransfer && evt.dataTransfer.files;
        if (dropped && dropped.length > 0) {
          addPendingFiles(dropped);
          el.promptInput.focus();
        }
      });
    }

    // Ctrl+V Screenshot / File Paste directly into Prompt Bar
    const handleClipboardPaste = (evt) => {
      if (state.activeWorkspace !== "chat") return;
      const cb = evt.clipboardData;
      if (!cb) return;
      const pastedFiles = [];
      if (cb.items && cb.items.length > 0) {
        for (let i = 0; i < cb.items.length; i += 1) {
          const item = cb.items[i];
          if (item && item.kind === "file") {
            const rawFile = item.getAsFile();
            if (!rawFile) continue;
            if (!rawFile.name || rawFile.name === "image.png") {
              state.pastedImgCounter += 1;
              const mime = rawFile.type || "image/png";
              const ext = mime.includes("jpeg") ? "jpg" : mime.includes("webp") ? "webp" : "png";
              const named = new File([rawFile], `pasted_screenshot_${state.pastedImgCounter}.${ext}`, {
                type: mime,
              });
              pastedFiles.push(named);
            } else {
              pastedFiles.push(rawFile);
            }
          }
        }
      } else if (cb.files && cb.files.length > 0) {
        pastedFiles.push(...Array.from(cb.files));
      }
      if (pastedFiles.length > 0) {
        evt.preventDefault();
        addPendingFiles(pastedFiles);
        showToast(`Pasted ${pastedFiles.length} file(s) into prompt bar.`, "info");
      }
    };
    el.promptInput.addEventListener("paste", handleClipboardPaste);

    if (el.superModelsUpgradeBtn) {
      el.superModelsUpgradeBtn.addEventListener("click", () => {
        openPlansModal(
          "Unlock all 32+ RF Optimization, Surrogate Modeling, PyAEDT & Automation Super Models — pay via UPI for instant 24h provisional Pro access!"
        );
      });
    }

    if (el.superModelsSearchInput) {
      el.superModelsSearchInput.addEventListener("input", () => {
        state.superModelSearch = el.superModelsSearchInput.value || "";
        renderSuperModelsSection();
      });
    }

    if (el.superModelsCategoryBar) {
      el.superModelsCategoryBar.querySelectorAll("[data-sm-cat]").forEach((btn) => {
        btn.addEventListener("click", () => {
          state.superModelCategory = btn.getAttribute("data-sm-cat") || "all";
          renderSuperModelsSection();
        });
      });
    }

    el.loadSamplePatchBtn.addEventListener("click", () => loadTouchstoneSample("patch"));
    el.loadSampleMimoBtn.addEventListener("click", () => loadTouchstoneSample("mimo"));
    if (el.loadSampleMimo4Btn) {
      el.loadSampleMimo4Btn.addEventListener("click", () => loadTouchstoneSample("mimo4"));
    }

    el.showLMatchToggle.addEventListener("change", () => {
      drawSmithAndSweep();
      if (el.showLMatchToggle.checked) startLMatchAnimation();
    });

    if (el.exportTouchstonePyBtn) {
      el.exportTouchstonePyBtn.addEventListener("click", async () => {
        if (!state.rfAnalysis || el.exportTouchstonePyBtn.disabled) return;
        const aid = state.rfAnalysis.analysis_id;
        const origHtml = el.exportTouchstonePyBtn.innerHTML;
        el.exportTouchstonePyBtn.disabled = true;
        el.exportTouchstonePyBtn.classList.add("building");
        el.exportTouchstonePyBtn.innerHTML = '<span class="btn-spinner" aria-hidden="true"></span><span>Building .py...</span>';
        showToast("Generating Python post-processing script...", "info");
        try {
          const resp = await apiFetch(`/api/rf/script/${encodeURIComponent(aid)}`, { method: "POST" });
          const data = await resp.json().catch(() => ({}));
          if (resp.status === 402 && data.upgrade_required) {
            openPlansModal(data.detail);
            return;
          }
          if (!resp.ok) throw new Error(data.detail || "Failed to generate Python script");
          triggerBrowserDownload(
            data.download_url || `/api/rf/script/${encodeURIComponent(aid)}/download`,
            data.filename || `rf_postprocess_${aid}.py`
          );
          showToast(`Python script ${data.filename || ""} download started.`, "success");
        } catch (err) {
          showToast(err.message || "Python script export failed.", "error");
        } finally {
          el.exportTouchstonePyBtn.disabled = false;
          el.exportTouchstonePyBtn.classList.remove("building");
          el.exportTouchstonePyBtn.innerHTML = origHtml;
        }
      });
    }

    el.exportTouchstonePdfBtn.addEventListener("click", async () => {
      if (!state.rfAnalysis || el.exportTouchstonePdfBtn.disabled) return;
      const aid = state.rfAnalysis.analysis_id;
      const origHtml = el.exportTouchstonePdfBtn.innerHTML;
      el.exportTouchstonePdfBtn.disabled = true;
      el.exportTouchstonePdfBtn.classList.add("building");
      el.exportTouchstonePdfBtn.innerHTML = '<span class="btn-spinner" aria-hidden="true"></span><span>Building PDF...</span>';
      showToast("Building Touchstone PDF Report...", "info");
      try {
        const resp = await apiFetch(`/api/rf/report/${encodeURIComponent(aid)}/pdf`, { method: "POST" });
        const data = await resp.json().catch(() => ({}));
        if (resp.status === 402 && data.upgrade_required) {
          openPlansModal(data.detail);
          return;
        }
        if (!resp.ok) throw new Error(data.detail || "Failed to build PDF report");
        triggerBrowserDownload(data.download_url, `rf_touchstone_report_${aid}.pdf`);
        showToast("Touchstone PDF report download started.", "success");
      } catch (err) {
        showToast(err.message || "Report build failed.", "error");
      } finally {
        el.exportTouchstonePdfBtn.disabled = false;
        el.exportTouchstonePdfBtn.classList.remove("building");
        el.exportTouchstonePdfBtn.innerHTML = origHtml;
      }
    });

    const handleCanvasHover = (canvasEl, evt) => {
      if (!state.rfAnalysis) return;
      const pts = (state.rfAnalysis.sweeps && state.rfAnalysis.sweeps.smith_raw) || [];
      if (pts.length === 0) return;
      const rect = canvasEl.getBoundingClientRect();
      const x = evt.clientX - rect.left;
      const y = evt.clientY - rect.top;

      let nextIdx = 0;
      if (canvasEl === el.smithCanvas) {
        const cx = rect.width * 0.5;
        const cy = rect.height * 0.5;
        const rad = Math.min(rect.width, rect.height) * 0.41;
        const re = (x - cx) / rad;
        const im = -(y - cy) / rad;
        let bestDist = Infinity;
        pts.forEach((p, idx) => {
          const d = (p.re - re) * (p.re - re) + (p.im - im) * (p.im - im);
          if (d < bestDist) {
            bestDist = d;
            nextIdx = idx;
          }
        });
      } else {
        const padL = 46;
        const pw = Math.max(80, rect.width - padL - 16);
        const norm = Math.max(0, Math.min(1, (x - padL) / pw));
        nextIdx = Math.min(pts.length - 1, Math.round(norm * (pts.length - 1)));
      }
      if (state.rfHoverRaf) {
        window.cancelAnimationFrame(state.rfHoverRaf);
      }
      state.rfHoverRaf = window.requestAnimationFrame(() => {
        state.rfHoverRaf = null;
        if (state.rfAnalysis && state.canvasOpen && state.canvasTab === "smith") {
          updateTouchstoneHover(nextIdx);
        }
      });
    };

    el.smithCanvas.addEventListener("mousemove", (evt) => handleCanvasHover(el.smithCanvas, evt));
    el.sweepCanvas.addEventListener("mousemove", (evt) => handleCanvasHover(el.sweepCanvas, evt));

    el.copySkillCodeBtn.addEventListener("click", async () => {
      if (!state.skillRun) return;
      await copyTextToClipboard(state.skillRun.artifact_content || state.skillRun.markdown || "");
      showToast("Copied generated script to clipboard.", "success");
    });

    el.downloadSkillFileBtn.addEventListener("click", () => {
      if (!state.skillRun) return;
      const fname = state.skillRun.artifact_filename || "pyaedt_script.py";
      if (state.skillRun.download_url) {
        triggerBrowserDownload(state.skillRun.download_url, fname);
        return;
      }
      const content = state.skillRun.artifact_content || state.skillRun.markdown || "";
      if (!content) return;
      const blob = new Blob([content], { type: "text/x-python;charset=utf-8" });
      const blobUrl = URL.createObjectURL(blob);
      triggerBrowserDownload(blobUrl, fname);
      setTimeout(() => URL.revokeObjectURL(blobUrl), 1500);
    });

    if (el.closeSmPreviewModalBtn) {
      el.closeSmPreviewModalBtn.addEventListener("click", closeSuperModelPreviewModal);
    }
    if (el.smPreviewCloseBtn) {
      el.smPreviewCloseBtn.addEventListener("click", closeSuperModelPreviewModal);
    }
    if (el.superModelPreviewModal) {
      el.superModelPreviewModal.addEventListener("click", (evt) => {
        if (evt.target === el.superModelPreviewModal) closeSuperModelPreviewModal();
      });
    }
    if (el.copySmPreviewCodeBtn) {
      el.copySmPreviewCodeBtn.addEventListener("click", async () => {
        const code = el.smPreviewCode ? el.smPreviewCode.textContent || "" : "";
        if (!code) return;
        await copyTextToClipboard(code);
        showToast("Copied sample snippet to clipboard.", "success");
      });
    }
    if (el.smPreviewLaunchBtn) {
      el.smPreviewLaunchBtn.addEventListener("click", () => {
        const targetModel = activePreviewModelObj;
        closeSuperModelPreviewModal();
        if (targetModel) launchSuperModel(targetModel);
      });
    }

    document.querySelectorAll(".canvas-tab").forEach((tabBtn) => {
      tabBtn.addEventListener("click", () => {
        switchCanvasTab(tabBtn.getAttribute("data-canvas-tab") || "motion");
      });
    });

    el.promptInput.addEventListener("input", () => {
      autoResizePromptInput();
      updateSendButtonState();
    });

    el.promptInput.addEventListener("keydown", (evt) => {
      if (evt.key === "Enter" && !evt.shiftKey && !evt.isComposing && evt.keyCode !== 229) {
        evt.preventDefault();
        const q = el.promptInput.value.trim();
        if ((q || state.pendingFiles.length > 0) && !state.generating) {
          if (typeof el.promptForm.requestSubmit === "function") {
            el.promptForm.requestSubmit();
          } else {
            submitMessage(q, q, false);
          }
        }
      }
    });

    el.promptForm.addEventListener("submit", (evt) => {
      evt.preventDefault();
      const q = el.promptInput.value.trim();
      if (q || state.pendingFiles.length > 0) submitMessage(q, q, false);
    });

    el.openCanvasChip.addEventListener("click", () => setCanvasOpen(!state.canvasOpen));
    el.headerCanvasBtn.addEventListener("click", () => setCanvasOpen(!state.canvasOpen));
    el.canvasCloseBtn.addEventListener("click", () => setCanvasOpen(false));

    if (el.canvasPopoutLink) {
      el.canvasPopoutLink.addEventListener("click", (evt) => {
        if (!state.activeDetail || !state.activeDetail.motion_url) {
          evt.preventDefault();
        }
      });
    }

    el.canvasRefreshBtn.addEventListener("click", () => {
      if (state.canvasTab === "motion" && state.activeDetail && state.activeDetail.motion_url) {
        el.motionFrame.classList.add("frame-loading");
        el.motionFrame.src = `${state.activeDetail.motion_url}?r=${Date.now()}`;
      } else if (state.canvasTab === "smith" && state.rfAnalysis) {
        drawSmithAndSweep();
        startLMatchAnimation();
      } else if (state.canvasTab === "skill" && state.skillRun) {
        renderSkillResult(state.skillRun);
      }
    });

    el.canvasFullscreenBtn.addEventListener("click", () => {
      setCanvasFullscreen(!state.canvasFullscreen);
    });

    el.motionFrame.addEventListener("load", syncIframeTheme);

    if (typeof window.ResizeObserver === "function" && el.promptDock && el.chatScroll) {
      const dockObserver = new window.ResizeObserver(() => {
        if (state.activeWorkspace === "chat") {
          el.chatScroll.style.paddingBottom = `${el.promptDock.offsetHeight + 24}px`;
        }
      });
      dockObserver.observe(el.promptDock);
    }

    window.addEventListener("beforeunload", () => {
      cancelAllAnimationLoops();
      pauseMotionFrame();
    });
    window.addEventListener("pagehide", () => {
      cancelAllAnimationLoops();
      pauseMotionFrame();
    });

    el.sectionNav.querySelectorAll(".sec-pill").forEach((pill) => {
      pill.addEventListener("click", () => {
        const targetId = pill.getAttribute("data-target");
        const targetEl = targetId ? document.getElementById(targetId) : null;
        el.sectionNav.querySelectorAll(".sec-pill").forEach((p) => p.classList.toggle("active", p === pill));
        if (targetEl) targetEl.scrollIntoView({ behavior: "smooth", block: "start" });
      });
    });

    window.addEventListener("resize", () => {
      updateMobileDesktopBanner();
      autoResizePromptInput();
      el.canvasResizer.classList.toggle("hidden", !state.canvasOpen || window.innerWidth < 1024);
      if (state.canvasOpen && state.canvasTab === "smith" && state.rfAnalysis) {
        drawSmithAndSweep();
      }
      if (state.activeWorkspace === "design") {
        scheduleDesignSystemRender();
      }
    });

    window.addEventListener("keydown", (evt) => {
      if (evt.key === "Escape") {
        if (state.canvasFullscreen) setCanvasFullscreen(false);
        if (!el.plansModal.classList.contains("hidden")) closePlansModal();
        if (el.authModal && !el.authModal.classList.contains("hidden")) closeAuthModal();
        if (!el.byokModal.classList.contains("hidden")) el.byokModal.classList.add("hidden");
        if (el.projectModal && !el.projectModal.classList.contains("hidden")) closeProjectModal();
        if (el.skillBuilderModal && !el.skillBuilderModal.classList.contains("hidden")) closeSkillBuilderModal();
      }
    });
  }

  async function boot() {
    initTheme();
    loadByokKeys();
    loadProCode();
    loadModelSelection();
    loadActiveProjectId();
    loadLocalRecentSlugs();
    try {
      if (window.localStorage.getItem(SIDEBAR_STORAGE_KEY) === "1" && !isNarrowScreen()) {
        setSidebarCollapsed(true);
      }
      const savedWidth = window.localStorage.getItem(CANVAS_WIDTH_STORAGE_KEY);
      if (savedWidth) applyCanvasWidthPct(savedWidth);
    } catch (_err) {
      // Ignore
    }

    updateMobileDesktopBanner();
    initCanvasResizer();
    clearMotionFrame();
    renderSuggestionCards();
    autoResizePromptInput();
    updateSendButtonState();
    bindEvents();

    await fetchAuthMe();
    await fetchBillingStatus();
    await fetchStatus();
    try {
      await fetchRecentTopics();
    } catch (err) {
      showError(err.message || "Unable to connect to Concept Studio API.");
    }
    // Prefetch workspace badge counts cleanly in the background
    fetchProjects();
    fetchSuperModels();
    fetchSkills();
  }

  boot();
})();
