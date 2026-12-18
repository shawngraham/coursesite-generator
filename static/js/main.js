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

  document.addEventListener("DOMContentLoaded", function () {
    initEraSwitcher();
    initMaps();
  });
})();
