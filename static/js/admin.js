/* Admin dashboard: 6 KPIs, vehicles/category management, booking details & lifecycle, customer history, payments filter, returns & late-fee calculation */

document.addEventListener("DOMContentLoaded", () => {
  const bookingsBody = document.getElementById("adminBookingsBody");
  const vehiclesBody = document.getElementById("adminVehiclesBody");
  const returnsBody = document.getElementById("adminReturnsBody");
  const paymentsBody = document.getElementById("adminPaymentsBody");
  const customersBody = document.getElementById("adminCustomersBody");
  const topVehiclesBody = document.getElementById("adminTopVehiclesBody");
  const bookingFilter = document.getElementById("adminBookingFilter");
  const paymentFilter = document.getElementById("adminPaymentFilter");

  const vehicleSearch = document.getElementById("adminVehicleSearch");
  const vehicleTypeFilter = document.getElementById("adminVehicleTypeFilter");
  const vehicleCategoryFilter = document.getElementById("adminVehicleCategoryFilter");
  const vehicleStatusFilter = document.getElementById("adminVehicleStatusFilter");
  const resetVehicleFiltersBtn = document.getElementById("resetAdminVehicleFilters");
  const categorySummary = document.getElementById("adminCategorySummary");
  const loadingBar = document.getElementById("adminLoadingBar");
  const refreshAdminBtn = document.getElementById("refreshAdminBtn");

  if (!bookingsBody || !vehiclesBody) return;

  let cachedVehicles = [];
  let pendingAdminAction = null;
  let searchDebounceTimer = null;

  function openAdminActionModal({ title, message, showReason = false, defaultReason = "", confirmLabel = "Confirm", confirmClass = "btn-danger", onConfirm }) {
    const titleEl = document.getElementById("adminActionModalTitle");
    const msgEl = document.getElementById("adminActionMessage");
    const reasonGroup = document.getElementById("adminActionReasonGroup");
    const reasonInput = document.getElementById("adminActionReason");
    const confirmBtn = document.getElementById("adminActionConfirmBtn");

    if (titleEl) titleEl.textContent = title;
    if (msgEl) msgEl.textContent = message;
    if (reasonGroup) reasonGroup.style.display = showReason ? "block" : "none";
    if (reasonInput) reasonInput.value = defaultReason;
    if (confirmBtn) {
      confirmBtn.textContent = confirmLabel;
      confirmBtn.className = `btn ${confirmClass}`;
      confirmBtn.dataset.originalText = confirmLabel;
    }
    pendingAdminAction = onConfirm;
    openModal("adminActionModal");
  }

  const adminActionForm = document.getElementById("adminActionForm");
  if (adminActionForm) {
    adminActionForm.addEventListener("submit", async (e) => {
      e.preventDefault();
      if (!pendingAdminAction) return;
      const confirmBtn = document.getElementById("adminActionConfirmBtn");
      const reasonInput = document.getElementById("adminActionReason");
      const reasonVal = reasonInput ? reasonInput.value : "";
      setButtonLoading(confirmBtn, true, "Processing...");
      try {
        await pendingAdminAction(reasonVal);
        closeModal("adminActionModal");
        pendingAdminAction = null;
      } finally {
        setButtonLoading(confirmBtn, false);
      }
    });
  }

  async function loadStats() {
    try {
      const stats = await apiRequest("/api/admin/stats");
      const v = stats.vehicles || {};
      const c = stats.customers || {};
      const b = stats.bookings || {};
      const rev = stats.revenue || {};

      document.getElementById("kpiVehicles").textContent = Number(v.total_vehicles || 0);
      document.getElementById("kpiVehiclesSub").textContent = `Cars: ${Number(v.total_cars || 0)} | Bikes: ${Number(v.total_bikes || 0)} | Avail: ${Number(v.available_vehicles || 0)}`;

      document.getElementById("kpiCustomers").textContent = Number(c.total_customers || 0);
      document.getElementById("kpiCustomersSub").textContent = `Active accounts: ${Number(c.active_customers || 0)}`;

      document.getElementById("kpiBookings").textContent = Number(b.total_bookings || 0);
      document.getElementById("kpiBookingsSub").textContent = `Confirmed: ${Number(b.confirmed_bookings || 0)} | Active: ${Number(b.active_bookings || 0)}`;

      document.getElementById("kpiPendingBookings").textContent = Number(b.pending_bookings || 0);
      document.getElementById("kpiCompletedBookings").textContent = Number(b.completed_bookings || 0);
      document.getElementById("kpiCancelledSub").textContent = `Cancelled: ${Number(b.cancelled_bookings || 0)} | Rejected: ${Number(b.rejected_bookings || 0)}`;

      document.getElementById("kpiRevenue").textContent = formatMoney(rev.total_revenue);
      document.getElementById("kpiRevenueSub").textContent = `Pending: ${formatMoney(rev.pending_revenue)} | Refunded: ${formatMoney(rev.refunded_amount)}`;

      const top = stats.top_vehicles || [];
      topVehiclesBody.innerHTML = top.length
        ? top
            .map(
              (item) => `
            <tr>
              <td><strong>${escapeHtml(item.brand)} ${escapeHtml(item.model)}</strong></td>
              <td style="text-transform:capitalize;">${escapeHtml(item.vehicle_type)}</td>
              <td>${Number(item.booking_count || 0)}</td>
              <td><strong>${formatMoney(item.booked_value)}</strong></td>
            </tr>
          `
            )
            .join("")
        : `<tr><td colspan="4" class="empty-state">No booking statistics yet.</td></tr>`;
    } catch (err) {
      showToast(err.message, "error");
    }
  }

  async function loadCategories() {
    if (!categorySummary) return;
    try {
      const data = await apiRequest("/api/admin/categories");
      const cats = data.categories || [];
      categorySummary.innerHTML = cats
        .map(
          (cat) =>
            `<span class="spec-chip">${escapeHtml(cat.vehicle_type)}: ${escapeHtml(cat.category)} (${Number(cat.vehicle_count)})</span>`
        )
        .join("");

      if (vehicleCategoryFilter) {
        const currentVal = vehicleCategoryFilter.value;
        const uniqueCats = [...new Set(cats.map((c) => c.category))];
        vehicleCategoryFilter.innerHTML =
          `<option value="">All Categories</option>` +
          uniqueCats.map((name) => `<option value="${escapeHtml(name)}">${escapeHtml(name)}</option>`).join("");
        vehicleCategoryFilter.value = currentVal;
      }
    } catch {
      // Non-fatal
    }
  }

  async function loadBookings() {
    const status = bookingFilter ? bookingFilter.value : "";
    const qs = status ? `?status=${encodeURIComponent(status)}` : "";
    try {
      const data = await apiRequest(`/api/admin/bookings${qs}`);
      const rows = data.bookings || [];
      if (!rows.length) {
        bookingsBody.innerHTML = `<tr><td colspan="8" class="empty-state">No bookings found for this filter.</td></tr>`;
        return;
      }

      bookingsBody.innerHTML = rows
        .map((b) => {
          let actions = `<button class="btn btn-secondary btn-sm js-booking-details" data-id="${b.booking_id}" type="button">Details</button>`;
          if (b.booking_status === "pending") {
            actions += `<button class="btn btn-success btn-sm js-booking-action" data-id="${b.booking_id}" data-action="approve" type="button">Approve</button>`;
            actions += `<button class="btn btn-danger btn-sm js-booking-action" data-id="${b.booking_id}" data-action="reject" type="button">Reject</button>`;
          } else if (b.booking_status === "confirmed") {
            actions += `<button class="btn btn-primary btn-sm js-booking-action" data-id="${b.booking_id}" data-action="activate" type="button">Mark Picked Up</button>`;
            actions += `<button class="btn btn-success btn-sm js-open-return" data-id="${b.booking_id}" data-label="#${b.booking_id} - ${escapeHtml(b.brand)} ${escapeHtml(b.model)} (${escapeHtml(b.customer_name)})" type="button">Return</button>`;
            actions += `<button class="btn btn-secondary btn-sm js-admin-cancel" data-id="${b.booking_id}" type="button">Cancel</button>`;
          } else if (b.booking_status === "active") {
            actions += `<button class="btn btn-success btn-sm js-open-return" data-id="${b.booking_id}" data-label="#${b.booking_id} - ${escapeHtml(b.brand)} ${escapeHtml(b.model)} (${escapeHtml(b.customer_name)})" type="button">Process Return</button>`;
          }

          return `
            <tr>
              <td><strong>#${b.booking_id}</strong></td>
              <td>
                <strong>${escapeHtml(b.customer_name)}</strong>
                <div style="font-size:0.78rem; color:var(--text-subtle);">${escapeHtml(b.customer_email)}</div>
              </td>
              <td>
                <strong>${escapeHtml(b.brand)} ${escapeHtml(b.model)}</strong>
                <div style="font-size:0.78rem; color:var(--text-subtle);">${escapeHtml(b.registration_number)}</div>
              </td>
              <td>${escapeHtml(b.start_date)} &rarr; ${escapeHtml(b.end_date)} (${b.total_days}d)</td>
              <td><strong>${formatMoney(b.total_amount)}</strong></td>
              <td><span class="badge badge-${escapeHtml(b.booking_status)}">${escapeHtml(b.booking_status)}</span></td>
              <td><span class="badge badge-${escapeHtml(b.payment_status || "pending")}">${escapeHtml(b.payment_status || "pending")}</span></td>
              <td class="actions-cell">${actions}</td>
            </tr>
          `;
        })
        .join("");
    } catch (err) {
      bookingsBody.innerHTML = `<tr><td colspan="8" class="empty-state">${escapeHtml(err.message)}</td></tr>`;
    }
  }

  async function loadVehicles() {
    const params = new URLSearchParams();
    if (vehicleSearch && vehicleSearch.value.trim()) params.set("search", vehicleSearch.value.trim());
    if (vehicleTypeFilter && vehicleTypeFilter.value) params.set("vehicle_type", vehicleTypeFilter.value);
    if (vehicleCategoryFilter && vehicleCategoryFilter.value) params.set("category", vehicleCategoryFilter.value);
    if (vehicleStatusFilter && vehicleStatusFilter.value) params.set("status", vehicleStatusFilter.value);
    const qs = params.toString() ? `?${params.toString()}` : "";

    try {
      const data = await apiRequest(`/api/admin/vehicles${qs}`);
      cachedVehicles = data.vehicles || [];
      if (!cachedVehicles.length) {
        vehiclesBody.innerHTML = `<tr><td colspan="8" class="empty-state">No vehicles match your filters.</td></tr>`;
        return;
      }

      vehiclesBody.innerHTML = cachedVehicles
        .map((v) => {
          const nextStatus = v.status === "inactive" ? "available" : "inactive";
          const toggleLabel = v.status === "inactive" ? "Activate" : "Deactivate";
          return `
            <tr>
              <td>#${v.vehicle_id}</td>
              <td><strong>${escapeHtml(v.brand)} ${escapeHtml(v.model)}</strong> (${v.year})</td>
              <td style="text-transform:capitalize;">${escapeHtml(v.vehicle_type)} / ${escapeHtml(v.category)}</td>
              <td><code>${escapeHtml(v.registration_number)}</code></td>
              <td style="text-transform:capitalize;">${escapeHtml(v.fuel_type)}, ${escapeHtml(v.transmission)}, ${v.seating_capacity} seats</td>
              <td><strong>${formatMoney(v.daily_rate)}</strong></td>
              <td><span class="badge badge-${escapeHtml(v.status)}">${escapeHtml(v.status)}</span></td>
              <td class="actions-cell">
                <button class="btn btn-secondary btn-sm js-edit-vehicle" data-id="${v.vehicle_id}" type="button">Edit</button>
                <button class="btn btn-secondary btn-sm js-toggle-vehicle" data-id="${v.vehicle_id}" data-status="${nextStatus}" type="button">${toggleLabel}</button>
                <button class="btn btn-danger btn-sm js-delete-vehicle" data-id="${v.vehicle_id}" type="button">Delete</button>
              </td>
            </tr>
          `;
        })
        .join("");
    } catch (err) {
      vehiclesBody.innerHTML = `<tr><td colspan="8" class="empty-state">${escapeHtml(err.message)}</td></tr>`;
    }
  }

  async function loadReturns() {
    try {
      const data = await apiRequest("/api/admin/returns");
      const rows = data.returns || [];
      if (!rows.length) {
        returnsBody.innerHTML = `<tr><td colspan="8" class="empty-state">No returns processed yet.</td></tr>`;
        return;
      }
      returnsBody.innerHTML = rows
        .map(
          (r) => `
          <tr>
            <td>#${r.return_id}</td>
            <td>#${r.booking_id}</td>
            <td>${escapeHtml(r.customer_name)}</td>
            <td>${escapeHtml(r.brand)} ${escapeHtml(r.model)}</td>
            <td>${escapeHtml(r.actual_return_date)}</td>
            <td style="text-transform:capitalize;">${escapeHtml(String(r.vehicle_condition || "").replaceAll("_", " "))} &bull; Fuel: ${escapeHtml(String(r.fuel_level || "").replaceAll("_", " "))}</td>
            <td>${formatMoney(Number(r.late_fee || 0) + Number(r.damage_fee || 0))} <small style="color:var(--text-subtle);">(${formatMoney(r.late_fee)} late)</small></td>
            <td>${escapeHtml(r.processed_by_name)}</td>
          </tr>
        `
        )
        .join("");
    } catch (err) {
      returnsBody.innerHTML = `<tr><td colspan="8" class="empty-state">${escapeHtml(err.message)}</td></tr>`;
    }
  }

  async function loadPayments() {
    const status = paymentFilter ? paymentFilter.value : "";
    const qs = status ? `?status=${encodeURIComponent(status)}` : "";
    try {
      const data = await apiRequest(`/api/admin/payments${qs}`);
      const rows = data.payments || [];
      if (!rows.length) {
        paymentsBody.innerHTML = `<tr><td colspan="8" class="empty-state">No payment records found.</td></tr>`;
        return;
      }
      paymentsBody.innerHTML = rows
        .map(
          (p) => `
          <tr>
            <td><code>${escapeHtml(p.transaction_ref)}</code></td>
            <td>#${p.booking_id}</td>
            <td>${escapeHtml(p.customer_name)}</td>
            <td>${escapeHtml(p.brand)} ${escapeHtml(p.model)}</td>
            <td><strong>${formatMoney(p.amount)}</strong></td>
            <td style="text-transform:uppercase;">${escapeHtml(p.payment_method)}</td>
            <td><span class="badge badge-${escapeHtml(p.payment_status)}">${escapeHtml(p.payment_status)}</span></td>
            <td>
              <select class="js-payment-status" data-id="${p.payment_id}" style="width:auto; padding:0.3rem 0.5rem;">
                <option value="pending" ${p.payment_status === "pending" ? "selected" : ""}>Pending</option>
                <option value="paid" ${p.payment_status === "paid" ? "selected" : ""}>Paid</option>
                <option value="refunded" ${p.payment_status === "refunded" ? "selected" : ""}>Refunded</option>
                <option value="failed" ${p.payment_status === "failed" ? "selected" : ""}>Failed</option>
              </select>
            </td>
          </tr>
        `
        )
        .join("");
    } catch (err) {
      paymentsBody.innerHTML = `<tr><td colspan="8" class="empty-state">${escapeHtml(err.message)}</td></tr>`;
    }
  }

  async function loadCustomers() {
    try {
      const data = await apiRequest("/api/admin/customers");
      const rows = data.customers || [];
      if (!rows.length) {
        customersBody.innerHTML = `<tr><td colspan="8" class="empty-state">No customers registered.</td></tr>`;
        return;
      }
      customersBody.innerHTML = rows
        .map((c) => {
          const nextStatus = c.status === "active" ? "inactive" : "active";
          const btnLabel = c.status === "active" ? "Deactivate" : "Activate";
          return `
            <tr>
              <td>#${c.user_id}</td>
              <td><strong>${escapeHtml(c.full_name)}</strong></td>
              <td>
                <div>${escapeHtml(c.email)}</div>
                <small style="color:var(--text-subtle);">${escapeHtml(c.phone)}</small>
              </td>
              <td>${escapeHtml(c.driver_license_no || "—")}</td>
              <td>${Number(c.total_bookings || 0)}</td>
              <td><strong>${formatMoney(c.total_spent)}</strong></td>
              <td><span class="badge badge-${escapeHtml(c.status)}">${escapeHtml(c.status)}</span></td>
              <td class="actions-cell">
                <button class="btn btn-primary btn-sm js-view-cust-bookings" data-id="${c.user_id}" type="button">View Bookings</button>
                <button class="btn btn-secondary btn-sm js-toggle-customer" data-id="${c.user_id}" data-status="${nextStatus}" type="button">${btnLabel}</button>
              </td>
            </tr>
          `;
        })
        .join("");
    } catch (err) {
      customersBody.innerHTML = `<tr><td colspan="8" class="empty-state">${escapeHtml(err.message)}</td></tr>`;
    }
  }

  async function refreshAll() {
    if (loadingBar) loadingBar.style.display = "inline-flex";
    setButtonLoading(refreshAdminBtn, true, "Refreshing...");
    try {
      await Promise.all([loadStats(), loadCategories(), loadBookings(), loadVehicles(), loadReturns(), loadPayments(), loadCustomers()]);
    } finally {
      if (loadingBar) loadingBar.style.display = "none";
      setButtonLoading(refreshAdminBtn, false);
    }
  }

  if (refreshAdminBtn) {
    refreshAdminBtn.addEventListener("click", refreshAll);
  }

  // Late fee preview helper
  async function updateReturnPreview(bookingId, actualReturnDate) {
    const hint = document.getElementById("returnLateFeeHint");
    const lateFeeInput = document.getElementById("retLateFee");
    try {
      const data = await apiRequest(
        `/api/admin/returns/${bookingId}/preview?actual_return_date=${encodeURIComponent(actualReturnDate)}`
      );
      const p = data.preview;
      lateFeeInput.value = Number(p.suggested_late_fee || 0).toFixed(2);
      if (hint) {
        hint.style.display = "block";
        if (p.late_days > 0) {
          hint.className = "alert alert-warning";
          hint.textContent = `Scheduled return: ${p.end_date}. Overdue by ${p.late_days} day(s) @ ${p.late_fee_multiplier}x daily rate (${formatMoney(p.daily_rate_snapshot)}) = ${formatMoney(p.suggested_late_fee)} late fee.`;
        } else {
          hint.className = "alert alert-success";
          hint.textContent = `Scheduled return: ${p.end_date}. Returned on time ($0.00 late fee).`;
        }
      }
    } catch {
      if (hint) hint.style.display = "none";
    }
  }

  const retDateInput = document.getElementById("retDate");
  if (retDateInput) {
    retDateInput.addEventListener("change", () => {
      const bookingId = document.getElementById("returnBookingId").value;
      if (bookingId && retDateInput.value) {
        updateReturnPreview(bookingId, retDateInput.value);
      }
    });
  }

  // Booking actions & details
  bookingsBody.addEventListener("click", async (e) => {
    const detailsBtn = e.target.closest(".js-booking-details");
    if (detailsBtn) {
      const id = detailsBtn.dataset.id;
      const bodyEl = document.getElementById("bookingDetailsBody");
      document.getElementById("bookingDetailsTitle").textContent = `Booking #${id} Details`;
      bodyEl.innerHTML = "Loading...";
      openModal("bookingDetailsModal");
      try {
        const res = await apiRequest(`/api/admin/bookings/${id}`);
        const b = res.booking;
        const payments = res.payments || [];
        const ret = res.return_record;
        bodyEl.innerHTML = `
          <div class="spec-table" style="margin-top:0;">
            <div class="spec-item"><small>Customer</small><strong>${escapeHtml(b.customer_name)}</strong><br><small>${escapeHtml(b.customer_email)} | ${escapeHtml(b.customer_phone)}</small></div>
            <div class="spec-item"><small>Vehicle</small><strong>${escapeHtml(b.brand)} ${escapeHtml(b.model)} (${b.year})</strong><br><small>${escapeHtml(b.registration_number)} | ${escapeHtml(b.category)}</small></div>
            <div class="spec-item"><small>Rental Dates</small><strong>${escapeHtml(b.start_date)} &rarr; ${escapeHtml(b.end_date)}</strong><br><small>${b.total_days} day(s) @ ${formatMoney(b.daily_rate_snapshot)}/day</small></div>
            <div class="spec-item"><small>Status &amp; Total</small><span class="badge badge-${escapeHtml(b.booking_status)}">${escapeHtml(b.booking_status)}</span> <strong>${formatMoney(b.total_amount)}</strong></div>
            <div class="spec-item"><small>Pickup Hub</small><strong>${escapeHtml(b.pickup_location)}</strong></div>
            <div class="spec-item"><small>Driver License</small><strong>${escapeHtml(b.driver_license_no || "—")}</strong></div>
          </div>
          ${b.notes ? `<p><strong>Notes:</strong> ${escapeHtml(b.notes)}</p>` : ""}
          ${b.cancellation_reason ? `<p><strong>Reason:</strong> ${escapeHtml(b.cancellation_reason)}</p>` : ""}
          <h4 style="margin:1rem 0 0.5rem;">Payments (${payments.length})</h4>
          ${payments.map((p) => `<div style="font-size:0.88rem; margin-bottom:0.35rem;"><code>${escapeHtml(p.transaction_ref)}</code> &mdash; <strong>${formatMoney(p.amount)}</strong> (${escapeHtml(p.payment_method)}) <span class="badge badge-${escapeHtml(p.payment_status)}">${escapeHtml(p.payment_status)}</span></div>`).join("") || "<p>None</p>"}
          ${ret ? `<h4 style="margin:1rem 0 0.5rem;">Return Inspection</h4><p style="font-size:0.88rem; margin:0;">Returned: ${escapeHtml(ret.actual_return_date)} | Condition: ${escapeHtml(ret.vehicle_condition)} | Fuel: ${escapeHtml(ret.fuel_level)} | Late fee: ${formatMoney(ret.late_fee)} | Damage fee: ${formatMoney(ret.damage_fee)}</p>` : ""}
        `;
      } catch (err) {
        bodyEl.innerHTML = `<div class="alert alert-danger">${escapeHtml(err.message)}</div>`;
      }
      return;
    }

    const actionBtn = e.target.closest(".js-booking-action");
    if (actionBtn) {
      const id = actionBtn.dataset.id;
      const action = actionBtn.dataset.action;
      if (action === "reject") {
        openAdminActionModal({
          title: `Reject Booking #${id}`,
          message: "Rejecting a paid booking automatically triggers a refund.",
          showReason: true,
          defaultReason: "Vehicle unavailable / verification failed",
          confirmLabel: "Reject Booking",
          confirmClass: "btn-danger",
          onConfirm: async (reason) => {
            try {
              await apiRequest(`/api/admin/bookings/${id}/action`, {
                method: "POST",
                body: JSON.stringify({ action: "reject", reason }),
              });
              showToast(`Booking #${id} rejected.`, "success");
              refreshAll();
            } catch (err) {
              showToast(err.message, "error");
            }
          },
        });
        return;
      }
      setButtonLoading(actionBtn, true, "Updating...");
      try {
        await apiRequest(`/api/admin/bookings/${id}/action`, {
          method: "POST",
          body: JSON.stringify({ action }),
        });
        showToast(`Booking #${id} updated (${action}).`, "success");
        refreshAll();
      } catch (err) {
        showToast(err.message, "error");
        setButtonLoading(actionBtn, false);
      }
      return;
    }

    const cancelBtn = e.target.closest(".js-admin-cancel");
    if (cancelBtn) {
      const id = cancelBtn.dataset.id;
      openAdminActionModal({
        title: `Cancel Booking #${id}`,
        message: "Are you sure you want to cancel this confirmed booking? Paid bookings will be refunded.",
        showReason: true,
        defaultReason: "Cancelled by administrator",
        confirmLabel: "Cancel Booking",
        confirmClass: "btn-danger",
        onConfirm: async (reason) => {
          try {
            await apiRequest(`/api/admin/bookings/${id}/cancel`, {
              method: "POST",
              body: JSON.stringify({ reason: reason || "Cancelled by administrator" }),
            });
            showToast(`Booking #${id} cancelled.`, "success");
            refreshAll();
          } catch (err) {
            showToast(err.message, "error");
          }
        },
      });
      return;
    }

    const returnBtn = e.target.closest(".js-open-return");
    if (returnBtn) {
      const id = returnBtn.dataset.id;
      document.getElementById("returnBookingId").value = id;
      document.getElementById("returnBookingLabel").textContent = returnBtn.dataset.label;
      const nowLocal = new Date();
      nowLocal.setMinutes(nowLocal.getMinutes() - nowLocal.getTimezoneOffset());
      const nowStr = nowLocal.toISOString().slice(0, 16);
      document.getElementById("retDate").value = nowStr;
      document.getElementById("retOdometer").value = "";
      document.getElementById("retLateFee").value = "0.00";
      document.getElementById("retDamageFee").value = "0.00";
      document.getElementById("retRemarks").value = "";
      openModal("returnModal");
      updateReturnPreview(id, nowStr);
    }
  });

  if (bookingFilter) bookingFilter.addEventListener("change", loadBookings);
  if (paymentFilter) paymentFilter.addEventListener("change", loadPayments);

  [vehicleTypeFilter, vehicleCategoryFilter, vehicleStatusFilter].forEach((el) => {
    if (el) el.addEventListener("change", loadVehicles);
  });
  if (vehicleSearch) {
    vehicleSearch.addEventListener("input", () => {
      clearTimeout(searchDebounceTimer);
      searchDebounceTimer = setTimeout(loadVehicles, 250);
    });
  }
  if (resetVehicleFiltersBtn) {
    resetVehicleFiltersBtn.addEventListener("click", () => {
      if (vehicleSearch) vehicleSearch.value = "";
      if (vehicleTypeFilter) vehicleTypeFilter.value = "";
      if (vehicleCategoryFilter) vehicleCategoryFilter.value = "";
      if (vehicleStatusFilter) vehicleStatusFilter.value = "";
      loadVehicles();
    });
  }

  // Vehicle modal & CRUD
  const openAddVehicleBtn = document.getElementById("openAddVehicleBtn");
  const vehicleForm = document.getElementById("vehicleForm");
  const vTypeSelect = document.getElementById("vType");

  if (vTypeSelect) {
    vTypeSelect.addEventListener("change", () => {
      if (!document.getElementById("vehicleId").value) {
        document.getElementById("vSeats").value = vTypeSelect.value === "bike" ? "2" : "5";
      }
    });
  }

  if (openAddVehicleBtn) {
    openAddVehicleBtn.addEventListener("click", () => {
      document.getElementById("vehicleModalTitle").textContent = "Add New Vehicle";
      vehicleForm.reset();
      document.getElementById("vehicleId").value = "";
      document.getElementById("vYear").value = "2025";
      document.getElementById("vSeats").value = "5";
      document.getElementById("vDeposit").value = "200.00";
      openModal("vehicleModal");
    });
  }

  vehiclesBody.addEventListener("click", async (e) => {
    const editBtn = e.target.closest(".js-edit-vehicle");
    if (editBtn) {
      const id = Number(editBtn.dataset.id);
      const v = cachedVehicles.find((item) => item.vehicle_id === id);
      if (!v) return;
      document.getElementById("vehicleModalTitle").textContent = `Edit Vehicle #${v.vehicle_id}`;
      document.getElementById("vehicleId").value = v.vehicle_id;
      document.getElementById("vType").value = v.vehicle_type;
      document.getElementById("vCategory").value = v.category;
      document.getElementById("vBrand").value = v.brand;
      document.getElementById("vModel").value = v.model;
      document.getElementById("vYear").value = v.year;
      document.getElementById("vRegNo").value = v.registration_number;
      document.getElementById("vFuel").value = v.fuel_type;
      document.getElementById("vTransmission").value = v.transmission;
      document.getElementById("vSeats").value = v.seating_capacity;
      document.getElementById("vStatus").value = v.status;
      document.getElementById("vDailyRate").value = v.daily_rate;
      document.getElementById("vDeposit").value = v.security_deposit;
      document.getElementById("vImageUrl").value = v.image_url || "";
      document.getElementById("vDescription").value = v.description || "";
      openModal("vehicleModal");
      return;
    }

    const toggleBtn = e.target.closest(".js-toggle-vehicle");
    if (toggleBtn) {
      const id = Number(toggleBtn.dataset.id);
      const status = toggleBtn.dataset.status;
      try {
        await apiRequest(`/api/admin/vehicles/${id}/status`, {
          method: "PATCH",
          body: JSON.stringify({ status }),
        });
        showToast(`Vehicle #${id} set to ${status}.`, "success");
        refreshAll();
      } catch (err) {
        showToast(err.message, "error");
      }
      return;
    }

    const delBtn = e.target.closest(".js-delete-vehicle");
    if (delBtn) {
      const id = Number(delBtn.dataset.id);
      openAdminActionModal({
        title: `Delete Vehicle #${id}`,
        message: "This permanently removes the vehicle if it has no associated bookings.",
        showReason: false,
        confirmLabel: "Delete Vehicle",
        confirmClass: "btn-danger",
        onConfirm: async () => {
          try {
            await apiRequest(`/api/admin/vehicles/${id}`, { method: "DELETE" });
            showToast(`Vehicle #${id} deleted.`, "success");
            refreshAll();
          } catch (err) {
            showToast(err.message, "error");
          }
        },
      });
    }
  });

  if (vehicleForm) {
    vehicleForm.addEventListener("submit", async (e) => {
      e.preventDefault();
      const saveBtn = document.getElementById("vehicleSaveBtn");
      const id = document.getElementById("vehicleId").value;
      const payload = {
        vehicle_type: document.getElementById("vType").value,
        category: document.getElementById("vCategory").value,
        brand: document.getElementById("vBrand").value,
        model: document.getElementById("vModel").value,
        year: Number(document.getElementById("vYear").value),
        registration_number: document.getElementById("vRegNo").value,
        fuel_type: document.getElementById("vFuel").value,
        transmission: document.getElementById("vTransmission").value,
        seating_capacity: Number(document.getElementById("vSeats").value),
        status: document.getElementById("vStatus").value,
        daily_rate: document.getElementById("vDailyRate").value,
        security_deposit: document.getElementById("vDeposit").value,
        image_url: document.getElementById("vImageUrl").value,
        description: document.getElementById("vDescription").value,
      };
      setButtonLoading(saveBtn, true, "Saving...");
      try {
        if (id) {
          await apiRequest(`/api/admin/vehicles/${id}`, {
            method: "PUT",
            body: JSON.stringify(payload),
          });
          showToast(`Vehicle #${id} updated.`, "success");
        } else {
          await apiRequest("/api/admin/vehicles", {
            method: "POST",
            body: JSON.stringify(payload),
          });
          showToast("New vehicle added to fleet.", "success");
        }
        closeModal("vehicleModal");
        refreshAll();
      } catch (err) {
        showToast(err.message, "error");
      } finally {
        setButtonLoading(saveBtn, false);
      }
    });
  }

  // Return modal submit
  const returnForm = document.getElementById("returnForm");
  if (returnForm) {
    returnForm.addEventListener("submit", async (e) => {
      e.preventDefault();
      const submitBtn = document.getElementById("returnSubmitBtn");
      const bookingId = document.getElementById("returnBookingId").value;
      const payload = {
        actual_return_date: document.getElementById("retDate").value,
        odometer_reading: document.getElementById("retOdometer").value || null,
        fuel_level: document.getElementById("retFuel").value,
        vehicle_condition: document.getElementById("retCondition").value,
        late_fee: document.getElementById("retLateFee").value || "0.00",
        damage_fee: document.getElementById("retDamageFee").value || "0.00",
        remarks: document.getElementById("retRemarks").value,
      };
      setButtonLoading(submitBtn, true, "Completing...");
      try {
        await apiRequest(`/api/admin/returns/${bookingId}`, {
          method: "POST",
          body: JSON.stringify(payload),
        });
        closeModal("returnModal");
        showToast(`Return recorded and booking #${bookingId} completed.`, "success");
        refreshAll();
      } catch (err) {
        showToast(err.message, "error");
      } finally {
        setButtonLoading(submitBtn, false);
      }
    });
  }

  // Payment status dropdown
  paymentsBody.addEventListener("change", async (e) => {
    const sel = e.target.closest(".js-payment-status");
    if (!sel) return;
    const id = sel.dataset.id;
    try {
      await apiRequest(`/api/admin/payments/${id}`, {
        method: "PATCH",
        body: JSON.stringify({ payment_status: sel.value }),
      });
      showToast(`Payment #${id} updated to ${sel.value}.`, "success");
      refreshAll();
    } catch (err) {
      showToast(err.message, "error");
      loadPayments();
    }
  });

  // Customer actions: view bookings & toggle active/inactive
  customersBody.addEventListener("click", async (e) => {
    const viewBtn = e.target.closest(".js-view-cust-bookings");
    if (viewBtn) {
      const id = viewBtn.dataset.id;
      const bodyEl = document.getElementById("customerBookingsModalBody");
      document.getElementById("customerBookingsTitle").textContent = `Customer #${id} Booking History`;
      bodyEl.innerHTML = "Loading...";
      openModal("customerBookingsModal");
      try {
        const res = await apiRequest(`/api/admin/customers/${id}/bookings`);
        const cust = res.customer;
        const rows = res.bookings || [];
        document.getElementById("customerBookingsTitle").textContent = `${cust.full_name} — Booking History`;
        if (!rows.length) {
          bodyEl.innerHTML = `<p style="color:var(--text-muted);">No bookings found for ${escapeHtml(cust.full_name)}.</p>`;
          return;
        }
        bodyEl.innerHTML = `
          <div class="table-wrap">
            <table>
              <thead>
                <tr><th>#</th><th>Vehicle</th><th>Dates</th><th>Amount</th><th>Status</th><th>Payment</th></tr>
              </thead>
              <tbody>
                ${rows
                  .map(
                    (b) => `
                  <tr>
                    <td>#${b.booking_id}</td>
                    <td>${escapeHtml(b.brand)} ${escapeHtml(b.model)}</td>
                    <td>${escapeHtml(b.start_date)} &rarr; ${escapeHtml(b.end_date)}</td>
                    <td>${formatMoney(b.total_amount)}</td>
                    <td><span class="badge badge-${escapeHtml(b.booking_status)}">${escapeHtml(b.booking_status)}</span></td>
                    <td><span class="badge badge-${escapeHtml(b.payment_status || "pending")}">${escapeHtml(b.payment_status || "pending")}</span></td>
                  </tr>
                `
                  )
                  .join("")}
              </tbody>
            </table>
          </div>
        `;
      } catch (err) {
        bodyEl.innerHTML = `<div class="alert alert-danger">${escapeHtml(err.message)}</div>`;
      }
      return;
    }

    const btn = e.target.closest(".js-toggle-customer");
    if (!btn) return;
    const id = btn.dataset.id;
    const status = btn.dataset.status;
    try {
      await apiRequest(`/api/admin/customers/${id}/status`, {
        method: "PATCH",
        body: JSON.stringify({ status }),
      });
      showToast(`Customer #${id} set to ${status}.`, "success");
      refreshAll();
    } catch (err) {
      showToast(err.message, "error");
    }
  });

  refreshAll();
});
