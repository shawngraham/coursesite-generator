(function () {
  var rootEl = document.documentElement;
  var COURSE_CODE = rootEl.getAttribute("data-course-code") || "COURSE";
  var COMPACT_CODE = COURSE_CODE.replace(/\s+/g, "");
  var STORAGE_KEY = rootEl.getAttribute("data-era-key") || "course-site-era";
  var ERAS_ENABLED = rootEl.getAttribute("data-eras-enabled") === "true";

  var navCount = document.querySelectorAll(".nav-link[data-num]").length;
  var bbsRange = navCount > 1 ? "[1]-[" + Math.min(navCount, 9) + "]" : "[1]";

  var ERAS = {
    plato: {
      name: "PLATO IV",
      status: "PLATO IV TERMINAL // CERL UIUC (1972) // LESSON: " + COMPACT_CODE,
      footer: "512x512 Orange Plasma Display Simulation"
    },
    bbs: {
      name: "BBS (1988)",
      status: "CONNECTED 2400 BAUD 8-N-1 // ANSI-BBS // SYSOP: " + COMPACT_CODE,
      footer: "Press " + bbsRange + " or click menu to navigate boards"
    },
    web1995: {
      name: "1995 Web",
      status: "Netscape Navigator 1.1N // HTTP/1.0 // Document: Done",
      footer: "Best viewed at 800x600 with 256 colors"
    },
    web20: {
      name: "Web 2.0",
      status: COURSE_CODE + " [BETA] • Tagging, Mashups & Rich Media (2007)",
      footer: "Web 2.0 Ready • Valid XHTML & CSS"
    },
    modern: {
      name: "Modern",
      status: COURSE_CODE + " // Modern Web Interface",
      footer: "Responsive HTML5, CSS Grid & Web Components"
    }
  };

  var ORDER = ["plato", "bbs", "web1995", "web20", "modern"];

  function applyEra(era) {
    if (!ERAS[era]) era = "modern";
    rootEl.setAttribute("data-era", era);
    try { localStorage.setItem(STORAGE_KEY, era); } catch (e) {}

    var currentName = document.getElementById("era-current-name");
    var statusText = document.getElementById("era-status-text");
    var footerStamp = document.getElementById("era-footer-stamp");

    if (currentName) currentName.textContent = ERAS[era].name;
    if (statusText) statusText.textContent = ERAS[era].status;
    if (footerStamp) footerStamp.textContent = ERAS[era].footer;

    document.querySelectorAll("[data-era-choice]").forEach(function (btn) {
      btn.classList.toggle("is-selected", btn.getAttribute("data-era-choice") === era);
    });
  }

  function isTypingTarget(el) {
    if (!el) return false;
    var tag = el.tagName || "";
    return tag === "INPUT" || tag === "TEXTAREA" || tag === "SELECT" || el.isContentEditable;
  }

  function initEraSwitcher() {
    if (!ERAS_ENABLED) return;

    var toggle = document.getElementById("era-toggle-btn");
    var menu = document.getElementById("era-menu");
    var current = rootEl.getAttribute("data-era") || "modern";
    applyEra(current);

    if (toggle && menu) {
      toggle.addEventListener("click", function (e) {
        e.stopPropagation();
        var open = menu.hasAttribute("hidden");
        if (open) {
          menu.removeAttribute("hidden");
          toggle.setAttribute("aria-expanded", "true");
        } else {
          menu.setAttribute("hidden", "");
          toggle.setAttribute("aria-expanded", "false");
        }
      });

      document.addEventListener("click", function (e) {
        if (!menu.hasAttribute("hidden") && !menu.contains(e.target) && e.target !== toggle) {
          menu.setAttribute("hidden", "");
          toggle.setAttribute("aria-expanded", "false");
        }
      });
    }

    document.querySelectorAll("[data-era-choice]").forEach(function (btn) {
      btn.addEventListener("click", function () {
        applyEra(btn.getAttribute("data-era-choice"));
        if (menu && toggle) {
          menu.setAttribute("hidden", "");
          toggle.setAttribute("aria-expanded", "false");
        }
      });
    });

    document.addEventListener("keydown", function (e) {
      if (e.metaKey || e.ctrlKey || e.altKey) return;
      if (isTypingTarget(document.activeElement)) return;

      if (e.key && e.key.toLowerCase() === "e") {
        var cur = rootEl.getAttribute("data-era") || "modern";
        var next = ORDER[(ORDER.indexOf(cur) + 1) % ORDER.length];
        applyEra(next);
        return;
      }

      if (/^[1-9]$/.test(e.key) && rootEl.getAttribute("data-era") === "bbs") {
        var link = document.querySelector('.nav-link[data-num="' + e.key + '"]');
        if (link && link.href) {
          e.preventDefault();
          window.location.href = link.href;
        }
      }
    });
  }

  function initMaps() {
    var containers = document.querySelectorAll(".hist-map");
    if (!containers.length || typeof window.L === "undefined") return;

    containers.forEach(function (el) {
      var lat = parseFloat(el.getAttribute("data-lat") || "34.0689");
      var lon = parseFloat(el.getAttribute("data-lon") || "-118.4452");
      var zoom = parseInt(el.getAttribute("data-zoom") || "12", 10);
      var label = el.getAttribute("data-label") || "Location";
      var rawMarkers = el.getAttribute("data-markers") || "";

      el.innerHTML = "";
      var map = L.map(el).setView([lat, lon], zoom);
      L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
        maxZoom: 19,
        attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>'
      }).addTo(map);

      if (rawMarkers.trim()) {
        var points = [];
        rawMarkers.split(";").forEach(function (entry) {
          var parts = entry.split(",");
          if (parts.length >= 2) {
            var mLat = parseFloat(parts[0]);
            var mLon = parseFloat(parts[1]);
            var mTitle = parts.slice(2).join(",").trim() || label;
            if (!isNaN(mLat) && !isNaN(mLon)) {
              L.marker([mLat, mLon]).addTo(map).bindPopup(mTitle);
              points.push([mLat, mLon]);
            }
          }
        });
        if (points.length > 1) {
          map.fitBounds(points, { padding: [30, 30] });
        }
      } else {
        L.marker([lat, lon]).addTo(map).bindPopup(label).openPopup();
      }
    });
  }

function escapeHtml(str) {
    return str
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  function highlightTerms(text, terms) {
    var safe = escapeHtml(text);
    terms.forEach(function (term) {
      if (!term) return;
      var escaped = term.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
      safe = safe.replace(new RegExp("(" + escaped + ")", "gi"), "<mark>$1</mark>");
    });
    return safe;
  }

  function buildSnippet(text, terms) {
    if (!text) return "";
    var low = text.toLowerCase();
    var idx = -1;
    for (var i = 0; i < terms.length; i++) {
      var pos = low.indexOf(terms[i]);
      if (pos !== -1 && (idx === -1 || pos < idx)) idx = pos;
    }
    var start = idx > 45 ? idx - 45 : 0;
    var slice = text.slice(start, start + 135);
    if (start > 0) slice = "..." + slice;
    if (start + 135 < text.length) slice += "...";
    return highlightTerms(slice, terms);
  }

  function initSearch() {
    var box = document.getElementById("site-search");
    var input = document.getElementById("site-search-input");
    var panel = document.getElementById("search-results");
    if (!box || !input || !panel) return;

    var rootPrefix = rootEl.getAttribute("data-root") || "./";
    var indexCache = null;
    var loadingPromise = null;

    function loadIndex() {
      if (indexCache) return Promise.resolve(indexCache);
      if (loadingPromise) return loadingPromise;
      loadingPromise = fetch(rootPrefix + "search-index.json")
        .then(function (res) { return res.json(); })
        .then(function (data) {
          indexCache = Array.isArray(data) ? data : [];
          return indexCache;
        })
        .catch(function () {
          return [];
        });
      return loadingPromise;
    }

    function renderResults(query) {
      var q = query.trim().toLowerCase();
      if (q.length < 2) {
        panel.setAttribute("hidden", "");
        panel.innerHTML = "";
        return;
      }

      loadIndex().then(function (items) {
        var terms = q.split(/\s+/).filter(Boolean);
        var scored = [];

        items.forEach(function (item) {
          var titleLow = (item.title || "").toLowerCase();
          var secLow = (item.section || "").toLowerCase();
          var textLow = (item.text || "").toLowerCase();
          var hay = titleLow + " " + secLow + " " + textLow;

          var allMatch = terms.every(function (t) { return hay.indexOf(t) !== -1; });
          if (!allMatch) return;

          var score = 0;
          if (titleLow.indexOf(q) !== -1) score += 20;
          terms.forEach(function (t) {
            if (titleLow.indexOf(t) !== -1) score += 10;
            if (secLow.indexOf(t) !== -1) score += 4;
            if (textLow.indexOf(t) !== -1) score += 1;
          });
          scored.push({ item: item, score: score });
        });

        scored.sort(function (a, b) { return b.score - a.score; });
        var top = scored.slice(0, 8);

        if (!top.length) {
          panel.innerHTML = '<div class="search-empty">No matches for &ldquo;' + escapeHtml(query) + '&rdquo;.</div>';
        } else {
          panel.innerHTML = top.map(function (entry) {
            var it = entry.item;
            return (
              '<a class="search-result-item" href="' + escapeHtml(rootPrefix + it.url) + '">' +
              '<div class="search-result-head">' +
              '<strong>' + highlightTerms(it.title || "", terms) + '</strong>' +
              '<span class="search-kind">' + escapeHtml(it.kind || "Page") + '</span>' +
              '</div>' +
              '<div class="search-result-snippet">' + buildSnippet(it.text || "", terms) + '</div>' +
              '</a>'
            );
          }).join("");
        }
        panel.removeAttribute("hidden");
      });
    }

    input.addEventListener("focus", function () {
      loadIndex();
      if (input.value.trim().length >= 2) renderResults(input.value);
    });

    input.addEventListener("input", function () {
      renderResults(input.value);
    });

    input.addEventListener("keydown", function (e) {
      if (e.key === "Escape") {
        panel.setAttribute("hidden", "");
        input.blur();
      } else if (e.key === "Enter") {
        var first = panel.querySelector(".search-result-item");
        if (first && !panel.hasAttribute("hidden")) {
          e.preventDefault();
          window.location.href = first.href;
        }
      }
    });

    document.addEventListener("click", function (e) {
      if (!box.contains(e.target)) {
        panel.setAttribute("hidden", "");
      }
    });

    document.addEventListener("keydown", function (e) {
      if (e.key === "/" && !e.metaKey && !e.ctrlKey && !e.altKey && !isTypingTarget(document.activeElement)) {
        e.preventDefault();
        input.focus();
        input.select();
      }
    });
  }
  document.addEventListener("DOMContentLoaded", function () {
    initEraSwitcher();
    initSearch();
    initMaps();

  });
})();