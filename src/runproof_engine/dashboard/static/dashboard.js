/* RunProof Dashboard — minimal vanilla JS, no dependencies */

(function () {
  "use strict";

  // ---- Theme toggle -----------------------------------------------------
  const THEME_KEY = "runproof-theme";
  const root = document.documentElement;

  function applyTheme(theme) {
    root.setAttribute("data-theme", theme);
    try { localStorage.setItem(THEME_KEY, theme); } catch (_) {}
  }

  try {
    const saved = localStorage.getItem(THEME_KEY);
    if (saved === "light" || saved === "dark") applyTheme(saved);
  } catch (_) {}

  document.addEventListener("click", function (event) {
    const toggle = event.target.closest("[data-theme-toggle]");
    if (!toggle) return;
    const current = root.getAttribute("data-theme") || "dark";
    applyTheme(current === "dark" ? "light" : "dark");
  });

  // ---- Copy buttons -----------------------------------------------------
  document.addEventListener("click", async function (event) {
    const button = event.target.closest("[data-copy]");
    if (!button) return;
    const value = button.getAttribute("data-copy") || "";
    try {
      await navigator.clipboard.writeText(value);
      button.classList.add("copy-button--copied");
      const label = button.querySelector("span");
      const original = label ? label.textContent : "";
      if (label) label.textContent = "Copied";
      setTimeout(function () {
        button.classList.remove("copy-button--copied");
        if (label) label.textContent = original;
      }, 1400);
    } catch (_) {
      /* clipboard unavailable, ignore */
    }
  });

  // ---- Command palette --------------------------------------------------
  const palette = document.querySelector("[data-palette]");
  const paletteInput = document.querySelector("[data-palette-input]");
  const paletteList = document.querySelector("[data-palette-list]");
  const paletteItems = paletteList ? Array.from(paletteList.querySelectorAll(".palette__item")) : [];

  function openPalette() {
    if (!palette) return;
    palette.classList.add("palette--open");
    if (paletteInput) {
      paletteInput.value = "";
      filterPalette("");
      paletteInput.focus();
    }
  }

  function closePalette() {
    if (palette) palette.classList.remove("palette--open");
  }

  function filterPalette(query) {
    const needle = query.trim().toLowerCase();
    paletteItems.forEach(function (item) {
      const text = item.textContent.toLowerCase();
      const match = !needle || text.includes(needle);
      item.parentElement.style.display = match ? "" : "none";
    });
  }

  document.addEventListener("click", function (event) {
    if (event.target.closest("[data-palette-open]")) {
      openPalette();
      return;
    }
    if (palette && event.target === palette) {
      closePalette();
    }
  });

  if (paletteInput) {
    paletteInput.addEventListener("input", function () {
      filterPalette(paletteInput.value);
    });
  }

  document.addEventListener("keydown", function (event) {
    const isOpen = palette && palette.classList.contains("palette--open");
    if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === "k") {
      event.preventDefault();
      if (isOpen) closePalette(); else openPalette();
      return;
    }
    if (event.key === "Escape" && isOpen) {
      closePalette();
      return;
    }
    if (event.key === "Enter" && isOpen && paletteInput) {
      const query = paletteInput.value.trim().toLowerCase();
      if (!query) return;
      const firstVisible = paletteItems.find(function (item) {
        return item.parentElement.style.display !== "none";
      });
      if (firstVisible && firstVisible.getAttribute("href")) {
        window.location.href = firstVisible.getAttribute("href");
      }
    }
  });
})();
