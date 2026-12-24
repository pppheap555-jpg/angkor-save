(() => {
  const HISTORY_KEY = "angkor_save_history_v1";
  const PREFS_KEY = "angkor_save_prefs_v1";
  const SAMPLE_PUBLIC_URL = "https://www.tiktok.com/@tiktok/video/7106594312292453675";

  const state = {
    lang: "km",
    theme: "light",
    mode: "video",
    quality: 720,
    bitrate: 192,
    inspected: null,
    activeJobId: null,
    eventSource: null,
    pollTimer: null,
    historyFilter: "all",
    historyQuery: "",
    history: [],
    deferredInstallPrompt: null,
    lastError: null,
  };

  const els = {};

  function $(id) {
    return document.getElementById(id);
  }

  function t(key) {
    const dict = window.ANGKOR_I18N[state.lang] || window.ANGKOR_I18N.km;
    return dict[key] || key;
  }

  function showToast(msg) {
    els.toast.textContent = msg;
    els.toast.classList.remove("hidden");
    clearTimeout(showToast._timer);
    showToast._timer = setTimeout(() => {
      els.toast.classList.add("hidden");
    }, 3000);
  }

  function loadPrefs() {
    try {
      const saved = JSON.parse(localStorage.getItem(PREFS_KEY) || "{}");
      if (saved.lang === "km" || saved.lang === "en") state.lang = saved.lang;
      if (saved.theme === "light" || saved.theme === "dark") state.theme = saved.theme;
      if (saved.mode === "video" || saved.mode === "mp3") state.mode = saved.mode;
      if ([360, 480, 720, 1080].includes(saved.quality)) state.quality = saved.quality;
      if ([128, 192, 320].includes(saved.bitrate)) state.bitrate = saved.bitrate;
    } catch {
      // Ignore storage errors
    }
  }

  function savePrefs() {
    try {
      localStorage.setItem(
        PREFS_KEY,
        JSON.stringify({
          lang: state.lang,
          theme: state.theme,
          mode: state.mode,
          quality: state.quality,
          bitrate: state.bitrate,
        })
      );
    } catch {
      // Ignore storage errors
    }
  }

  function loadHistory() {
    try {
      const items = JSON.parse(localStorage.getItem(HISTORY_KEY) || "[]");
      state.history = Array.isArray(items) ? items : [];
    } catch {
      state.history = [];
    }
  }

  function saveHistory() {
    try {
      localStorage.setItem(HISTORY_KEY, JSON.stringify(state.history.slice(0, 100)));
    } catch {
      // Ignore storage errors
    }
    updateHistoryBadge();
  }

  function updateHistoryBadge() {
    els.historyCountBadge.textContent = String(state.history.length);
  }

  function applyTheme(theme) {
    state.theme = theme;
    document.documentElement.setAttribute("data-theme", theme);
    els.iconSun.classList.toggle("hidden", theme === "light");
    els.iconMoon.classList.toggle("hidden", theme === "dark");
    savePrefs();
  }

  function applyLanguage(lang) {
    state.lang = lang;
    document.documentElement.lang = lang;
    els.langToggleLabel.textContent = lang === "km" ? "EN" : "ខ្មែរ";

    document.querySelectorAll("[data-i18n]").forEach((node) => {
      const key = node.getAttribute("data-i18n");
      if (key) node.textContent = t(key);
    });
    document.querySelectorAll("[data-i18n-placeholder]").forEach((node) => {
      const key = node.getAttribute("data-i18n-placeholder");
      if (key) node.setAttribute("placeholder", t(key));
    });

    updateDownloadButtonLabel();
    detectUrlPlatform(els.urlInput.value);
    if (state.inspected) renderInspectedMedia(state.inspected);
    if (state.lastError && !els.errorBanner.classList.contains("hidden")) {
      showError(state.lastError);
    }
    renderHistory();
    savePrefs();
  }

  function formatDuration(sec) {
    if (!sec || sec <= 0) return "";
    const h = Math.floor(sec / 3600);
    const m = Math.floor((sec % 3600) / 60);
    const s = Math.floor(sec % 60);
    if (h > 0) {
      return `${h}:${String(m).padStart(2, "0")}:${String(s).padStart(2, "0")}`;
    }
    return `${m}:${String(s).padStart(2, "0")}`;
  }

  function formatBytes(bytes) {
    if (!bytes || bytes <= 0) return "";
    if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(0)} KB`;
    if (bytes < 1024 * 1024 * 1024) return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
    return `${(bytes / (1024 * 1024 * 1024)).toFixed(2)} GB`;
  }

  function formatRelativeTime(ts) {
    try {
      const locale = state.lang === "km" ? "km-KH" : "en-US";
      return new Intl.DateTimeFormat(locale, {
        month: "short",
        day: "numeric",
        hour: "2-digit",
        minute: "2-digit",
      }).format(new Date(ts * 1000));
    } catch {
      return "";
    }
  }

  function extractUrlFromText(raw) {
    if (!raw) return "";
    const trimmed = raw.trim();
    const match = trimmed.match(/https?:\/\/[^\s<>"']+/i);
    return match ? match[0].replace(/[.,);\]]+$/, "") : trimmed;
  }

  function detectUrlPlatform(raw) {
    const cleaned = extractUrlFromText(raw).toLowerCase();
    els.btnClearUrl.classList.toggle("hidden", !raw.trim());

    if (!cleaned) {
      els.detectedPlatformPill.classList.add("hidden");
      return null;
    }

    let platform = null;
    if (cleaned.includes("youtube.com/shorts/")) {
      platform = "youtube_shorts";
    } else if (cleaned.includes("youtube.com") || cleaned.includes("youtu.be")) {
      platform = "youtube_video";
    } else if (cleaned.includes("tiktok.com")) {
      platform = "tiktok_video";
    }

    if (platform) {
      els.detectedPlatformPill.textContent = t(`platform_${platform}`);
      els.detectedPlatformPill.classList.remove("hidden");
    } else {
      els.detectedPlatformPill.classList.add("hidden");
    }
    return platform;
  }

  function setMode(mode) {
    state.mode = mode;
    els.btnModeVideo.classList.toggle("is-selected", mode === "video");
    els.btnModeVideo.setAttribute("aria-checked", String(mode === "video"));
    els.btnModeMp3.classList.toggle("is-selected", mode === "mp3");
    els.btnModeMp3.setAttribute("aria-checked", String(mode === "mp3"));

    els.qualityGroup.classList.toggle("hidden", mode !== "video");
    els.bitrateGroup.classList.toggle("hidden", mode !== "mp3");
    updateDownloadButtonLabel();
    savePrefs();
  }

  function setQuality(q) {
    state.quality = q;
    document.querySelectorAll("[data-quality]").forEach((btn) => {
      const val = Number(btn.getAttribute("data-quality"));
      const active = val === q;
      btn.classList.toggle("is-selected", active);
      btn.setAttribute("aria-checked", String(active));
    });
    savePrefs();
  }

  function setBitrate(b) {
    state.bitrate = b;
    document.querySelectorAll("[data-bitrate]").forEach((btn) => {
      const val = Number(btn.getAttribute("data-bitrate"));
      const active = val === b;
      btn.classList.toggle("is-selected", active);
      btn.setAttribute("aria-checked", String(active));
    });
    savePrefs();
  }

  function updateDownloadButtonLabel() {
    els.btnDownloadLabel.textContent =
      state.mode === "mp3" ? t("btn_download_mp3") : t("btn_download_video");
  }

  function showError(errObj) {
    state.lastError = errObj;
    const msg =
      typeof errObj === "string"
        ? errObj
        : errObj && errObj.i18nKey
        ? t(errObj.i18nKey)
        : state.lang === "km"
        ? errObj.message_km || errObj.message_en
        : errObj.message_en || errObj.message_km;
    const suggestion =
      typeof errObj === "object" && errObj
        ? state.lang === "km"
          ? errObj.suggestion_km || ""
          : errObj.suggestion_en || ""
        : "";

    els.errorMessage.textContent = msg;
    els.errorSuggestion.textContent = suggestion;
    els.errorSuggestion.classList.toggle("hidden", !suggestion);
    els.errorBanner.classList.remove("hidden");
  }

  function clearError() {
    state.lastError = null;
    els.errorBanner.classList.add("hidden");
    els.errorMessage.textContent = "";
    els.errorSuggestion.textContent = "";
  }

  function switchTab(tabName) {
    const map = {
      downloader: { tab: els.tabDownloader, panel: els.panelDownloader },
      history: { tab: els.tabHistory, panel: els.panelHistory },
      guide: { tab: els.tabGuide, panel: els.panelGuide },
    };
    Object.entries(map).forEach(([key, pair]) => {
      const active = key === tabName;
      pair.tab.classList.toggle("is-active", active);
      pair.tab.setAttribute("aria-selected", String(active));
      pair.panel.classList.toggle("hidden", !active);
    });
    if (tabName === "history") {
      renderHistory();
    }
  }

  function setBusy(busyType) {
    const isBusy = Boolean(busyType);
    els.btnInspect.disabled = isBusy;
    els.btnDownload.disabled = isBusy;
    els.btnInspect.querySelector("span").textContent =
      busyType === "inspect" ? t("btn_inspecting") : t("btn_inspect");
    els.btnDownloadLabel.textContent =
      busyType === "download"
        ? t("btn_processing")
        : state.mode === "mp3"
        ? t("btn_download_mp3")
        : t("btn_download_video");
  }

  function renderInspectedMedia(media) {
    state.inspected = media;
    els.resultSurface.classList.remove("hidden");

    const isVertical = media.aspect_ratio === "9:16";
    els.previewThumbFrame.classList.toggle("is-vertical", isVertical);

    if (media.thumbnail_url) {
      const proxied = `/api/thumbnail?url=${encodeURIComponent(media.thumbnail_url)}`;
      els.previewThumb.src = proxied;
      els.previewThumb.onload = () => {
        els.previewThumb.classList.remove("hidden");
        els.previewThumbFallback.classList.add("hidden");
      };
      els.previewThumb.onerror = () => {
        els.previewThumb.classList.add("hidden");
        els.previewThumbFallback.classList.remove("hidden");
      };
    } else {
      els.previewThumb.classList.add("hidden");
      els.previewThumbFallback.classList.remove("hidden");
    }

    const dur = formatDuration(media.duration);
    els.previewDuration.textContent = dur;
    els.previewDuration.classList.toggle("hidden", !dur);

    els.previewPlatformBadge.textContent =
      state.lang === "km" ? media.platform_label_km : media.platform_label_en;

    els.previewLicenseBadge.textContent = media.is_creative_commons
      ? t("license_cc")
      : t("license_standard");
    els.previewLicenseBadge.classList.remove("hidden");

    els.previewTitle.textContent = media.title || "Untitled";
    els.previewUploader.textContent = media.uploader || "";

    if (Array.isArray(media.quality_options) && media.quality_options.length) {
      els.previewQualityChips.innerHTML = "";
      media.quality_options.forEach((opt) => {
        const chip = document.createElement("span");
        chip.className = `avail-chip ${opt.available ? "" : "is-missing"}`;
        const sizeLabel = opt.estimated_size ? ` · ${formatBytes(opt.estimated_size)}` : "";
        chip.textContent = `${opt.label}${sizeLabel}`;
        els.previewQualityChips.appendChild(chip);

        const pill = document.querySelector(`[data-quality="${opt.quality}"]`);
        if (pill) {
          pill.classList.toggle("is-unavailable", !opt.available);
        }
      });
      els.previewQualityChips.classList.remove("hidden");
    }
  }

  function validateClientInputs() {
    clearError();
    const rawUrl = els.urlInput.value.trim();
    if (!rawUrl) {
      showError({ i18nKey: "err_need_url" });
      els.urlInput.focus();
      return null;
    }
    if (!els.chkAuthorized.checked) {
      showError({ i18nKey: "err_need_auth" });
      els.chkAuthorized.focus();
      return null;
    }
    return rawUrl;
  }

  async function inspectMedia() {
    const rawUrl = validateClientInputs();
    if (!rawUrl) return;

    setBusy("inspect");
    els.jobProgressArea.classList.add("hidden");
    els.jobReadyArea.classList.add("hidden");

    try {
      const res = await fetch("/api/inspect", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ url: rawUrl, authorized: true }),
      });
      const data = await res.json();
      if (!res.ok) {
        showError(data.error || { i18nKey: "err_network" });
        return;
      }
      if (data.media?.normalized_url) {
        els.urlInput.value = data.media.normalized_url;
        detectUrlPlatform(data.media.normalized_url);
      }
      renderInspectedMedia(data.media);
    } catch {
      showError({ i18nKey: "err_network" });
    } finally {
      setBusy(null);
    }
  }

  function closeJobStreams() {
    if (state.eventSource) {
      state.eventSource.close();
      state.eventSource = null;
    }
    if (state.pollTimer) {
      clearInterval(state.pollTimer);
      state.pollTimer = null;
    }
  }

  function renderJobProgress(job) {
    els.resultSurface.classList.remove("hidden");
    els.jobProgressArea.classList.remove("hidden");
    els.jobReadyArea.classList.add("hidden");

    if (job.title) els.previewTitle.textContent = job.title;
    if (job.uploader) els.previewUploader.textContent = job.uploader;
    els.previewPlatformBadge.textContent =
      state.lang === "km" ? job.platform_label_km : job.platform_label_en;

    const isVertical = job.platform === "youtube_shorts" || job.platform === "tiktok_video";
    els.previewThumbFrame.classList.toggle("is-vertical", isVertical);

    if (job.thumbnail_url && !els.previewThumb.getAttribute("src")) {
      els.previewThumb.src = `/api/thumbnail?url=${encodeURIComponent(job.thumbnail_url)}`;
      els.previewThumb.onload = () => {
        els.previewThumb.classList.remove("hidden");
        els.previewThumbFallback.classList.add("hidden");
      };
    }

    const dur = formatDuration(job.duration);
    if (dur) {
      els.previewDuration.textContent = dur;
      els.previewDuration.classList.remove("hidden");
    }

    els.jobStageLabel.textContent =
      state.lang === "km" ? job.stage_label_km : job.stage_label_en;

    const pct = Math.min(100, Math.max(0, Number(job.progress || 0)));
    els.jobProgressFill.style.width = `${pct}%`;
    els.jobProgressbar.setAttribute("aria-valuenow", String(Math.round(pct)));

    const statsParts = [`${Math.round(pct)}%`];
    if (job.speed_text) statsParts.push(job.speed_text);
    if (typeof job.eta_seconds === "number" && job.eta_seconds > 0) {
      statsParts.push(`ETA ${job.eta_seconds}s`);
    }
    els.jobStatsLabel.textContent = statsParts.join(" · ");
  }

  function renderJobReady(job) {
    closeJobStreams();
    setBusy(null);
    els.resultSurface.classList.remove("hidden");
    els.jobProgressArea.classList.add("hidden");
    els.jobReadyArea.classList.remove("hidden");

    els.readyFilename.textContent = job.filename || "angkor-save-media";
    const metaParts = [job.actual_quality_label, formatBytes(job.file_size)].filter(Boolean);
    els.readyMeta.textContent = metaParts.join(" · ");

    els.btnSaveFile.href = job.download_url;
    els.btnSaveFile.setAttribute("download", job.filename || "angkor-save-media");

    // Show Web Share button if supported on device (great for iOS Save Video / Android Share)
    const canShare = typeof navigator.share === "function" && typeof navigator.canShare === "function";
    els.btnShareFile.classList.toggle("hidden", !canShare);
    els.btnShareFile.dataset.jobId = job.job_id;
    els.btnShareFile.dataset.filename = job.filename || "angkor-save-media";
    els.btnShareFile.dataset.mime = job.mime_type || "application/octet-stream";

    addHistoryEntry(job);
  }

  function addHistoryEntry(job) {
    const entry = {
      job_id: job.job_id,
      url: job.url,
      platform: job.platform,
      platform_label_km: job.platform_label_km,
      platform_label_en: job.platform_label_en,
      mode: job.mode,
      quality: job.quality,
      audio_bitrate: job.audio_bitrate,
      actual_quality_label: job.actual_quality_label,
      title: job.title || job.filename || job.url,
      uploader: job.uploader || "",
      thumbnail_url: job.thumbnail_url || "",
      filename: job.filename || "",
      file_size: job.file_size || 0,
      created_at: job.created_at || Math.floor(Date.now() / 1000),
    };
    state.history = [entry, ...state.history.filter((h) => h.job_id !== entry.job_id)].slice(0, 100);
    saveHistory();
  }

  function watchJobProgress(jobId) {
    closeJobStreams();
    state.activeJobId = jobId;

    const handleJobSnapshot = (job) => {
      if (job.status === "ready") {
        renderJobReady(job);
      } else if (job.status === "error") {
        closeJobStreams();
        setBusy(null);
        els.jobProgressArea.classList.add("hidden");
        showError(job.error || { i18nKey: "err_network" });
      } else if (job.status === "cancelled") {
        closeJobStreams();
        setBusy(null);
        els.jobProgressArea.classList.add("hidden");
      } else {
        renderJobProgress(job);
      }
    };

    const startPolling = () => {
      if (state.pollTimer) return;
      state.pollTimer = setInterval(async () => {
        try {
          const res = await fetch(`/api/jobs/${jobId}`);
          const data = await res.json();
          if (!res.ok) {
            closeJobStreams();
            setBusy(null);
            showError(data.error || { i18nKey: "err_network" });
            return;
          }
          handleJobSnapshot(data.job);
        } catch {
          // Wait for next poll tick
        }
      }, 900);
    };

    if (typeof EventSource !== "undefined") {
      const es = new EventSource(`/api/jobs/${jobId}/events`);
      state.eventSource = es;
      es.onmessage = (evt) => {
        try {
          const job = JSON.parse(evt.data);
          handleJobSnapshot(job);
        } catch {
          // Ignore malformed event
        }
      };
      es.onerror = () => {
        if (state.eventSource) {
          state.eventSource.close();
          state.eventSource = null;
        }
        startPolling();
      };
    } else {
      startPolling();
    }
  }

  async function startDownloadJob(event) {
    if (event) event.preventDefault();
    const rawUrl = validateClientInputs();
    if (!rawUrl) return;

    setBusy("download");
    els.jobReadyArea.classList.add("hidden");

    try {
      const res = await fetch("/api/jobs", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          url: rawUrl,
          mode: state.mode,
          quality: state.quality,
          audio_bitrate: state.bitrate,
          authorized: true,
        }),
      });
      const data = await res.json();
      if (!res.ok) {
        setBusy(null);
        showError(data.error || { i18nKey: "err_network" });
        return;
      }
      renderJobProgress(data.job);
      watchJobProgress(data.job.job_id);
    } catch {
      setBusy(null);
      showError({ i18nKey: "err_network" });
    }
  }

  async function cancelActiveJob() {
    if (!state.activeJobId) return;
    const jid = state.activeJobId;
    closeJobStreams();
    setBusy(null);
    els.jobProgressArea.classList.add("hidden");
    try {
      await fetch(`/api/jobs/${jid}`, { method: "DELETE" });
    } catch {
      // Ignore cleanup failure
    }
  }

  async function shareFileToPhone() {
    const jid = els.btnShareFile.dataset.jobId;
    const filename = els.btnShareFile.dataset.filename || "angkor-save-media";
    const mime = els.btnShareFile.dataset.mime || "application/octet-stream";
    if (!jid) return;

    try {
      els.btnShareFile.disabled = true;
      const res = await fetch(`/api/files/${jid}`);
      if (!res.ok) throw new Error("fetch failed");
      const blob = await res.blob();
      const file = new File([blob], filename, { type: mime });
      if (navigator.canShare && navigator.canShare({ files: [file] })) {
        await navigator.share({
          files: [file],
          title: filename,
        });
      } else {
        showToast(t("toast_share_unsupported"));
      }
    } catch (err) {
      if (err && err.name !== "AbortError") {
        showToast(t("toast_share_unsupported"));
      }
    } finally {
      els.btnShareFile.disabled = false;
    }
  }

  function renderHistory() {
    const q = state.historyQuery.trim().toLowerCase();
    const filtered = state.history.filter((item) => {
      if (state.historyFilter === "mp3" && item.mode !== "mp3") return false;
      if (
        ["youtube_video", "youtube_shorts", "tiktok_video"].includes(state.historyFilter) &&
        item.platform !== state.historyFilter
      ) {
        return false;
      }
      if (q) {
        const hay = `${item.title} ${item.uploader} ${item.url} ${item.actual_quality_label}`.toLowerCase();
        if (!hay.includes(q)) return false;
      }
      return true;
    });

    els.historyList.innerHTML = "";
    els.historyEmpty.classList.toggle("hidden", filtered.length > 0);

    filtered.forEach((item) => {
      const card = document.createElement("article");
      card.className = "history-item";

      const thumb = document.createElement("img");
      thumb.className = "history-thumb";
      thumb.alt = "";
      thumb.src = item.thumbnail_url
        ? `/api/thumbnail?url=${encodeURIComponent(item.thumbnail_url)}`
        : "/static/icons/icon-64.png";
      thumb.onerror = () => {
        thumb.src = "/static/icons/icon-64.png";
      };

      const info = document.createElement("div");
      info.className = "history-info";

      const title = document.createElement("h3");
      title.className = "history-title";
      title.textContent = item.title;

      const sub = document.createElement("div");
      sub.className = "history-sub";
      const pLabel = state.lang === "km" ? item.platform_label_km : item.platform_label_en;
      const parts = [
        pLabel,
        item.actual_quality_label,
        formatBytes(item.file_size),
        formatRelativeTime(item.created_at),
      ].filter(Boolean);
      sub.textContent = parts.join(" · ");

      info.appendChild(title);
      info.appendChild(sub);

      const actions = document.createElement("div");
      actions.className = "history-actions";

      const btnRe = document.createElement("button");
      btnRe.type = "button";
      btnRe.className = "btn-tool btn-tool-accent";
      btnRe.textContent = t("history_redownload");
      btnRe.addEventListener("click", () => handleHistoryRedownload(item));

      const btnCopy = document.createElement("button");
      btnCopy.type = "button";
      btnCopy.className = "btn-tool";
      btnCopy.textContent = t("history_copy");
      btnCopy.addEventListener("click", () => copyText(item.url));

      const btnDel = document.createElement("button");
      btnDel.type = "button";
      btnDel.className = "btn-tool danger-text";
      btnDel.textContent = t("history_delete");
      btnDel.addEventListener("click", () => {
        state.history = state.history.filter((h) => h.job_id !== item.job_id);
        saveHistory();
        renderHistory();
      });

      actions.appendChild(btnRe);
      actions.appendChild(btnCopy);
      actions.appendChild(btnDel);

      card.appendChild(thumb);
      card.appendChild(info);
      card.appendChild(actions);
      els.historyList.appendChild(card);
    });
  }

  async function handleHistoryRedownload(item) {
    // Check if the converted file is still cached on the server
    try {
      const check = await fetch(`/api/jobs/${item.job_id}`);
      if (check.ok) {
        const data = await check.json();
        if (data.job && data.job.status === "ready" && data.job.download_url) {
          showToast(t("toast_download_started"));
          const a = document.createElement("a");
          a.href = data.job.download_url;
          a.download = data.job.filename || "angkor-save-media";
          document.body.appendChild(a);
          a.click();
          a.remove();
          return;
        }
      }
    } catch {
      // Fall back to fresh download
    }

    switchTab("downloader");
    els.urlInput.value = item.url;
    detectUrlPlatform(item.url);
    setMode(item.mode === "mp3" ? "mp3" : "video");
    if (item.mode === "mp3" && [128, 192, 320].includes(item.audio_bitrate)) {
      setBitrate(item.audio_bitrate);
    } else if ([360, 480, 720, 1080].includes(item.quality)) {
      setQuality(item.quality);
    }
    if (els.chkAuthorized.checked) {
      startDownloadJob();
    } else {
      showError({ i18nKey: "err_need_auth" });
      els.chkAuthorized.focus();
    }
  }

  async function copyText(text) {
    if (!text) {
      showToast(t("toast_nothing_copy"));
      return;
    }
    try {
      await navigator.clipboard.writeText(text);
      showToast(t("toast_copied"));
    } catch {
      showToast(t("toast_nothing_copy"));
    }
  }

  async function pasteUrlFromClipboard() {
    try {
      if (!navigator.clipboard || !navigator.clipboard.readText) {
        throw new Error("no clipboard API");
      }
      const text = await navigator.clipboard.readText();
      if (!text || !text.trim()) {
        showToast(t("toast_nothing_copy"));
        return;
      }
      const cleaned = extractUrlFromText(text);
      els.urlInput.value = cleaned;
      detectUrlPlatform(cleaned);
      clearError();
      showToast(t("toast_pasted"));
    } catch {
      els.urlInput.focus();
      showToast(t("toast_paste_denied"));
    }
  }

  function openShareModal() {
    const currentOrigin = window.location.origin;
    els.shareAppUrlInput.value = currentOrigin;
    els.appQrFallback.classList.add("hidden");
    els.appQrImage.classList.remove("hidden");
    els.appQrImage.onload = () => {
      els.appQrImage.classList.remove("hidden");
      els.appQrFallback.classList.add("hidden");
    };
    els.appQrImage.onerror = () => {
      els.appQrImage.classList.add("hidden");
      els.appQrFallback.classList.remove("hidden");
    };
    els.appQrImage.src = `/api/qr?data=${encodeURIComponent(currentOrigin)}`;
    els.modalShare.classList.remove("hidden");
  }

  function openPolicyModal() {
    els.modalPolicy.classList.remove("hidden");
  }

  function closeModals() {
    els.modalShare.classList.add("hidden");
    els.modalPolicy.classList.add("hidden");
  }

  function init() {
    // Bind elements
    els.langToggleLabel = $("lang-toggle-label");
    els.btnLangToggle = $("btn-lang-toggle");
    els.btnThemeToggle = $("btn-theme-toggle");
    els.iconSun = $("icon-sun");
    els.iconMoon = $("icon-moon");
    els.btnOpenShareModal = $("btn-open-share-modal");

    els.tabDownloader = $("tab-downloader");
    els.tabHistory = $("tab-history");
    els.tabGuide = $("tab-guide");
    els.panelDownloader = $("panel-downloader");
    els.panelHistory = $("panel-history");
    els.panelGuide = $("panel-guide");
    els.historyCountBadge = $("history-count-badge");

    els.downloadForm = $("download-form");
    els.urlInput = $("url-input");
    els.detectedPlatformPill = $("detected-platform-pill");
    els.btnClearUrl = $("btn-clear-url");
    els.btnCopyUrl = $("btn-copy-url");
    els.btnPasteUrl = $("btn-paste-url");
    els.btnSampleUrl = $("btn-sample-url");

    els.btnModeVideo = $("btn-mode-video");
    els.btnModeMp3 = $("btn-mode-mp3");
    els.qualityGroup = $("quality-selector-group");
    els.bitrateGroup = $("bitrate-selector-group");

    els.chkAuthorized = $("chk-authorized");
    els.btnOpenPolicy = $("btn-open-policy");
    els.btnInspect = $("btn-inspect");
    els.btnDownload = $("btn-download");
    els.btnDownloadLabel = $("btn-download-label");

    els.errorBanner = $("error-banner");
    els.errorMessage = $("error-message");
    els.errorSuggestion = $("error-suggestion");
    els.btnDismissError = $("btn-dismiss-error");

    els.resultSurface = $("result-surface");
    els.previewThumbFrame = $("preview-thumb-frame");
    els.previewThumb = $("preview-thumb");
    els.previewThumbFallback = $("preview-thumb-fallback");
    els.previewDuration = $("preview-duration");
    els.previewPlatformBadge = $("preview-platform-badge");
    els.previewLicenseBadge = $("preview-license-badge");
    els.previewTitle = $("preview-title");
    els.previewUploader = $("preview-uploader");
    els.previewQualityChips = $("preview-quality-chips");

    els.jobProgressArea = $("job-progress-area");
    els.jobStageLabel = $("job-stage-label");
    els.jobStatsLabel = $("job-stats-label");
    els.jobProgressbar = $("job-progressbar");
    els.jobProgressFill = $("job-progress-fill");
    els.btnCancelJob = $("btn-cancel-job");

    els.jobReadyArea = $("job-ready-area");
    els.readyFilename = $("ready-filename");
    els.readyMeta = $("ready-meta");
    els.btnSaveFile = $("btn-save-file");
    els.btnShareFile = $("btn-share-file");

    els.historySearchInput = $("history-search-input");
    els.btnClearHistory = $("btn-clear-history");
    els.historyList = $("history-list");
    els.historyEmpty = $("history-empty");

    els.modalShare = $("modal-share");
    els.btnCloseShareModal = $("btn-close-share-modal");
    els.appQrImage = $("app-qr-image");
    els.appQrFallback = $("app-qr-fallback");
    els.shareAppUrlInput = $("share-app-url-input");
    els.btnCopyAppUrl = $("btn-copy-app-url");
    els.btnPwaInstall = $("btn-pwa-install");

    els.modalPolicy = $("modal-policy");
    els.btnClosePolicyModal = $("btn-close-policy-modal");
    els.btnFooterPolicy = $("btn-footer-policy");
    els.btnFooterInstall = $("btn-footer-install");
    els.toast = $("toast");

    loadPrefs();
    loadHistory();
    updateHistoryBadge();
    applyTheme(state.theme);
    setMode(state.mode);
    setQuality(state.quality);
    setBitrate(state.bitrate);
    applyLanguage(state.lang);

    // Event bindings
    els.btnLangToggle.addEventListener("click", () => {
      applyLanguage(state.lang === "km" ? "en" : "km");
    });

    els.btnThemeToggle.addEventListener("click", () => {
      applyTheme(state.theme === "light" ? "dark" : "light");
    });

    els.tabDownloader.addEventListener("click", () => switchTab("downloader"));
    els.tabHistory.addEventListener("click", () => switchTab("history"));
    els.tabGuide.addEventListener("click", () => switchTab("guide"));

    els.urlInput.addEventListener("input", (e) => {
      detectUrlPlatform(e.target.value);
      clearError();
    });

    els.urlInput.addEventListener("paste", () => {
      setTimeout(() => {
        const cleaned = extractUrlFromText(els.urlInput.value);
        if (cleaned && cleaned !== els.urlInput.value) {
          els.urlInput.value = cleaned;
        }
        detectUrlPlatform(els.urlInput.value);
        clearError();
      }, 0);
    });

    els.btnClearUrl.addEventListener("click", () => {
      els.urlInput.value = "";
      detectUrlPlatform("");
      clearError();
      els.resultSurface.classList.add("hidden");
      state.inspected = null;
      els.urlInput.focus();
    });

    els.btnCopyUrl.addEventListener("click", () => copyText(els.urlInput.value.trim()));
    els.btnPasteUrl.addEventListener("click", pasteUrlFromClipboard);

    els.btnSampleUrl.addEventListener("click", () => {
      els.urlInput.value = SAMPLE_PUBLIC_URL;
      detectUrlPlatform(SAMPLE_PUBLIC_URL);
      clearError();
    });

    els.btnModeVideo.addEventListener("click", () => setMode("video"));
    els.btnModeMp3.addEventListener("click", () => setMode("mp3"));

    document.querySelectorAll("[data-quality]").forEach((btn) => {
      btn.addEventListener("click", () => setQuality(Number(btn.getAttribute("data-quality"))));
    });
    document.querySelectorAll("[data-bitrate]").forEach((btn) => {
      btn.addEventListener("click", () => setBitrate(Number(btn.getAttribute("data-bitrate"))));
    });

    els.btnInspect.addEventListener("click", inspectMedia);
    els.downloadForm.addEventListener("submit", startDownloadJob);
    els.btnCancelJob.addEventListener("click", cancelActiveJob);
    els.btnDismissError.addEventListener("click", clearError);

    els.btnSaveFile.addEventListener("click", () => {
      showToast(t("toast_download_started"));
    });
    els.btnShareFile.addEventListener("click", shareFileToPhone);

    els.historySearchInput.addEventListener("input", (e) => {
      state.historyQuery = e.target.value;
      renderHistory();
    });

    document.querySelectorAll("[data-filter]").forEach((btn) => {
      btn.addEventListener("click", () => {
        state.historyFilter = btn.getAttribute("data-filter") || "all";
        document.querySelectorAll("[data-filter]").forEach((b) => {
          b.classList.toggle("is-active", b === btn);
        });
        renderHistory();
      });
    });

    els.btnClearHistory.addEventListener("click", () => {
      if (!state.history.length) return;
      if (window.confirm(t("confirm_clear_history"))) {
        state.history = [];
        saveHistory();
        renderHistory();
        showToast(t("toast_history_cleared"));
      }
    });

    // Modals
    els.btnOpenShareModal.addEventListener("click", openShareModal);
    els.btnFooterInstall.addEventListener("click", openShareModal);
    els.btnCloseShareModal.addEventListener("click", closeModals);
    els.btnCopyAppUrl.addEventListener("click", () => copyText(els.shareAppUrlInput.value));

    els.btnOpenPolicy.addEventListener("click", openPolicyModal);
    els.btnFooterPolicy.addEventListener("click", openPolicyModal);
    els.btnClosePolicyModal.addEventListener("click", closeModals);

    [els.modalShare, els.modalPolicy].forEach((backdrop) => {
      backdrop.addEventListener("click", (e) => {
        if (e.target === backdrop) closeModals();
      });
    });

    document.addEventListener("keydown", (e) => {
      if (e.key === "Escape") closeModals();
    });

    // PWA install prompt
    window.addEventListener("beforeinstallprompt", (e) => {
      e.preventDefault();
      state.deferredInstallPrompt = e;
      els.btnPwaInstall.classList.remove("hidden");
    });

    els.btnPwaInstall.addEventListener("click", async () => {
      if (!state.deferredInstallPrompt) return;
      state.deferredInstallPrompt.prompt();
      await state.deferredInstallPrompt.userChoice;
      state.deferredInstallPrompt = null;
      els.btnPwaInstall.classList.add("hidden");
    });

    if ("serviceWorker" in navigator) {
      navigator.serviceWorker.register("/sw.js").catch(() => {});
    }
  }

  document.addEventListener("DOMContentLoaded", init);
})();
