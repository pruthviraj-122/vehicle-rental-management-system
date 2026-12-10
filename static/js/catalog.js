/* Catalog search, separate Cars & Bikes sections, date-availability filtering, and live rendering */

document.addEventListener("DOMContentLoaded", () => {
  const filterForm = document.getElementById("catalogFilterForm");
  const heroForm = document.getElementById("heroSearchForm");
  const typeInput = document.getElementById("filterVehicleType");
  const carsSection = document.getElementById("carsSection");
  const bikesSection = document.getElementById("bikesSection");
  const carsGrid = document.getElementById("carsGrid");
  const bikesGrid = document.getElementById("bikesGrid");
  const carsCount = document.getElementById("carsCount");
  const bikesCount = document.getElementById("bikesCount");
  const countLabel = document.getElementById("catalogCount");
  const resetBtn = document.getElementById("resetFiltersBtn");
  const filterSubmitBtn = document.getElementById("filterSubmitBtn");
  const loadingBanner = document.getElementById("catalogLoading");
  const errorBanner = document.getElementById("catalogError");
  const heroStartInput = document.getElementById("heroStartDate");
  const heroEndInput = document.getElementById("heroEndDate");
  const filterStartInput = document.getElementById("filterStartDate");
  const filterEndInput = document.getElementById("filterEndDate");

  if (!filterForm || !carsGrid || !bikesGrid) return;

  let activeRequestId = 0;

  function syncDateRange(startEl, endEl) {
    if (!startEl || !endEl) return;
    startEl.addEventListener("change", () => {
      if (startEl.value) {
        endEl.min = startEl.value;
        if (endEl.value && endEl.value < startEl.value) {
          endEl.value = startEl.value;
        }
      }
    });
  }

  syncDateRange(heroStartInput, heroEndInput);
  syncDateRange(filterStartInput, filterEndInput);

  function setCatalogError(message) {
    if (!errorBanner) return;
    if (message) {
      errorBanner.textContent = message;
      errorBanner.style.display = "block";
    } else {
      errorBanner.textContent = "";
      errorBanner.style.display = "none";
    }
  }

  function renderCard(v) {
    const fallback = v.vehicle_type === "car" ? "/static/images/car-sedan.svg" : "/static/images/bike-cruiser.svg";
    const imgUrl = escapeHtml(v.image_url || fallback);
    const rating = Number(v.avg_rating || 0).toFixed(1);
    const rate = Number(v.daily_rate || 0).toFixed(2);
    const deposit = Number(v.security_deposit || 0).toFixed(0);
    return `
      <article class="vehicle-card">
        <div class="vehicle-card-media">
          <img src="${imgUrl}"
               alt="${escapeHtml(v.brand)} ${escapeHtml(v.model)}"
               onerror="this.onerror=null;this.src='${fallback}';">
          <span class="vehicle-type-tag">${escapeHtml(v.category)}</span>
          <span class="vehicle-rating-tag">&#9733; ${rating} (${Number(v.review_count || 0)})</span>
        </div>
        <div class="vehicle-card-body">
          <h3 class="vehicle-card-title">${escapeHtml(v.brand)} ${escapeHtml(v.model)}</h3>
          <div class="vehicle-card-sub">${escapeHtml(v.year)} &bull; ${escapeHtml(v.registration_number)}</div>
          <div class="spec-chips">
            <span class="spec-chip">${escapeHtml(v.fuel_type)}</span>
            <span class="spec-chip">${escapeHtml(v.transmission)}</span>
            <span class="spec-chip">${escapeHtml(v.seating_capacity)} seats</span>
          </div>
          <div class="vehicle-card-footer">
            <div class="price-block">
              <strong>$${rate}</strong>
              <span>/ day</span>
              <div class="deposit-note">Deposit $${deposit}</div>
            </div>
            <a class="btn btn-primary btn-sm" href="/vehicles/${Number(v.vehicle_id)}">View &amp; Book</a>
          </div>
        </div>
      </article>
    `;
  }

  function renderVehicles(vehicles) {
    const selectedType = typeInput.value;
    const cars = vehicles.filter((v) => v.vehicle_type === "car");
    const bikes = vehicles.filter((v) => v.vehicle_type === "bike");

    if (countLabel) {
      countLabel.textContent = `Showing ${vehicles.length} vehicle(s)`;
    }
    if (carsCount) carsCount.textContent = `${cars.length} car(s)`;
    if (bikesCount) bikesCount.textContent = `${bikes.length} bike(s)`;

    if (carsSection) {
      carsSection.style.display = selectedType === "bike" ? "none" : "block";
    }
    if (bikesSection) {
      bikesSection.style.display = selectedType === "car" ? "none" : "block";
    }

    carsGrid.innerHTML = cars.length
      ? cars.map(renderCard).join("")
      : `<div class="card empty-state" style="grid-column: 1 / -1;">No cars match your selected filters or dates.</div>`;

    bikesGrid.innerHTML = bikes.length
      ? bikes.map(renderCard).join("")
      : `<div class="card empty-state" style="grid-column: 1 / -1;">No bikes match your selected filters or dates.</div>`;
  }

  async function fetchAndRenderCatalog() {
    const startVal = filterStartInput ? filterStartInput.value : "";
    const endVal = filterEndInput ? filterEndInput.value : "";

    setCatalogError("");

    if ((startVal && !endVal) || (!startVal && endVal)) {
      const msg = "Please select both start and end dates to check availability.";
      setCatalogError(msg);
      showToast(msg, "error");
      return;
    }
    if (startVal && endVal) {
      const days = calculateInclusiveDays(startVal, endVal);
      if (days <= 0) {
        const msg = "End date must be on or after the start date.";
        setCatalogError(msg);
        showToast(msg, "error");
        return;
      }
    }

    const params = new URLSearchParams();
    const fields = ["vehicle_type", "search", "fuel_type", "transmission", "max_rate", "start_date", "end_date", "sort"];
    fields.forEach((field) => {
      const el = filterForm.elements[field];
      if (el && el.value.trim()) {
        params.set(field, el.value.trim());
      }
    });

    const requestId = ++activeRequestId;
    if (loadingBanner) loadingBanner.style.display = "flex";
    setButtonLoading(filterSubmitBtn, true, "Filtering...");

    try {
      const data = await apiRequest(`/api/vehicles?${params.toString()}`);
      if (requestId !== activeRequestId) return;
      renderVehicles(data.vehicles || []);
    } catch (err) {
      if (requestId !== activeRequestId) return;
      setCatalogError(err.message);
      showToast(err.message, "error");
    } finally {
      if (requestId === activeRequestId) {
        if (loadingBanner) loadingBanner.style.display = "none";
        setButtonLoading(filterSubmitBtn, false);
      }
    }
  }

  document.querySelectorAll(".type-pill").forEach((pill) => {
    pill.addEventListener("click", () => {
      document.querySelectorAll(".type-pill").forEach((p) => p.classList.remove("active"));
      pill.classList.add("active");
      typeInput.value = pill.dataset.type || "";
      fetchAndRenderCatalog();
    });
  });

  filterForm.addEventListener("submit", (e) => {
    e.preventDefault();
    fetchAndRenderCatalog();
  });

  if (heroForm) {
    heroForm.addEventListener("submit", (e) => {
      e.preventDefault();
      const heroType = document.getElementById("heroVehicleType").value;
      const heroStart = document.getElementById("heroStartDate").value;
      const heroEnd = document.getElementById("heroEndDate").value;

      const days = calculateInclusiveDays(heroStart, heroEnd);
      if (days <= 0) {
        showToast("Return date must be on or after pickup date.", "error");
        return;
      }

      typeInput.value = heroType;
      document.querySelectorAll(".type-pill").forEach((p) => {
        p.classList.toggle("active", (p.dataset.type || "") === heroType);
      });
      document.getElementById("filterStartDate").value = heroStart;
      document.getElementById("filterEndDate").value = heroEnd;

      fetchAndRenderCatalog();
      document.getElementById("fleetCatalog").scrollIntoView({ behavior: "smooth" });
    });
  }

  if (resetBtn) {
    resetBtn.addEventListener("click", () => {
      filterForm.reset();
      typeInput.value = "";
      document.querySelectorAll(".type-pill").forEach((p) => {
        p.classList.toggle("active", (p.dataset.type || "") === "");
      });
      fetchAndRenderCatalog();
    });
  }
});
