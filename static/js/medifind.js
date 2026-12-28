/* MediFind Web Interactivity */
(function () {
  // Mobile menu toggle
  const menuBtn = document.getElementById("mf-menu-toggle");
  const header = document.querySelector(".mf-header");
  if (menuBtn && header) {
    menuBtn.addEventListener("click", () => {
      header.classList.toggle("nav-open");
    });
  }

  // Radius slider readout
  document.querySelectorAll("[data-radius-input]").forEach((input) => {
    const targetId = input.getAttribute("data-radius-input");
    const output = document.getElementById(targetId);
    if (!output) return;
    const sync = () => {
      output.textContent = `${input.value} km`;
    };
    input.addEventListener("input", sync);
    sync();
  });

  // GPS Auto-detect helper
  document.querySelectorAll("[data-detect-location]").forEach((btn) => {
    btn.addEventListener("click", () => {
      if (!navigator.geolocation) {
        alert("Geolocation is not supported by your browser. Please enter your pincode or city.");
        return;
      }
      const original = btn.textContent;
      btn.textContent = "Locating...";
      btn.disabled = true;
      navigator.geolocation.getCurrentPosition(
        (pos) => {
          const latEl = document.getElementById("mf-lat");
          const lngEl = document.getElementById("mf-lng");
          const locLabel = document.getElementById("mf-location-label");
          if (latEl) latEl.value = pos.coords.latitude.toFixed(5);
          if (lngEl) lngEl.value = pos.coords.longitude.toFixed(5);
          if (locLabel) locLabel.value = `${pos.coords.latitude.toFixed(4)}, ${pos.coords.longitude.toFixed(4)}`;
          btn.textContent = "Location set";
          btn.disabled = false;
        },
        () => {
          alert("Unable to detect location. Please enter your pincode or city manually.");
          btn.textContent = original;
          btn.disabled = false;
        },
        { enableHighAccuracy: true, timeout: 8000 }
      );
    });
  });

  // Auth / OTP mode toggle on login page
  const tabBtns = document.querySelectorAll("[data-tab-target]");
  tabBtns.forEach((btn) => {
    btn.addEventListener("click", () => {
      const group = btn.closest("[data-tab-group]");
      if (!group) return;
      const target = btn.getAttribute("data-tab-target");
      group.querySelectorAll("[data-tab-target]").forEach((b) => {
        b.classList.toggle("mf-btn-primary", b === btn);
        b.classList.toggle("mf-btn-outline", b !== btn);
      });
      group.querySelectorAll("[data-tab-panel]").forEach((panel) => {
        panel.hidden = panel.getAttribute("data-tab-panel") !== target;
      });
    });
  });
})();


(function () {
  const input = document.getElementById("mf-query");
  const list = document.getElementById("mf-med-suggestions");
  if (!input || !list) return;
  let timer;
  input.addEventListener("input", () => {
    clearTimeout(timer);
    const q = input.value.trim();
    if (q.length < 2) { list.innerHTML = ""; return; }
    timer = setTimeout(async () => {
      try {
        const r = await fetch(`/medicines/suggestions/?q=${encodeURIComponent(q)}`);
        const data = await r.json();
        list.innerHTML = "";
        (data.suggestions || []).forEach(s => {
          const opt = document.createElement("option");
          opt.value = s.name;
          opt.label = [s.brand, s.strength].filter(Boolean).join(" · ");
          list.appendChild(opt);
        });
      } catch (e) { /* silent */ }
    }, 200);
  });
})();