/* Customer dashboard, booking history page, and payment history page */

document.addEventListener("DOMContentLoaded", () => {
  const bookingsBody = document.getElementById("customerBookingsBody");
  const paymentsBody = document.getElementById("customerPaymentsBody");
  const bookingFilter = document.getElementById("bookingHistoryFilter");
  const paymentFilter = document.getElementById("paymentHistoryFilter");
  const reviewForm = document.getElementById("reviewForm");
  const cancelForm = document.getElementById("cancelForm");

  let cachedBookings = [];
  let cachedPayments = [];

  function renderBookingsTable() {
    if (!bookingsBody) return;
    const statusVal = bookingFilter ? bookingFilter.value : "";
    const rows = statusVal
      ? cachedBookings.filter((b) => b.booking_status === statusVal)
      : cachedBookings;

    if (!rows.length) {
      bookingsBody.innerHTML = `<tr><td colspan="7" class="empty-state">No matching bookings found. <a href="/">Browse our fleet</a>.</td></tr>`;
      return;
    }

    bookingsBody.innerHTML = rows
      .map((b) => {
        const canCancel = b.booking_status === "pending" || b.booking_status === "confirmed";
        const canReview = b.booking_status === "completed" && !b.review_id;
        const extraFee = Number(b.late_fee || 0) + Number(b.damage_fee || 0);

        let actionsHtml = "";
        if (canCancel) {
          actionsHtml += `<button class="btn btn-danger btn-sm js-cancel-btn" data-id="${b.booking_id}" type="button">Cancel</button>`;
        }
        if (canReview) {
          actionsHtml += `<button class="btn btn-primary btn-sm js-review-btn" data-id="${b.booking_id}" data-vehicle="${escapeHtml(b.brand)} ${escapeHtml(b.model)}" type="button">Leave Review</button>`;
        }
        if (b.review_id) {
          actionsHtml += `<span class="badge badge-confirmed">Rated ${b.review_rating}/5</span>`;
        }
        if (!actionsHtml) {
          actionsHtml = `<span style="color:var(--text-subtle); font-size:0.82rem;">No actions</span>`;
        }

        return `
          <tr>
            <td><strong>#${b.booking_id}</strong></td>
            <td>
              <a href="/vehicles/${b.vehicle_id}"><strong>${escapeHtml(b.brand)} ${escapeHtml(b.model)}</strong></a>
              <div style="font-size:0.8rem; color:var(--text-subtle);">${escapeHtml(b.registration_number)} &bull; ${escapeHtml(b.pickup_location)}</div>
            </td>
            <td>
              <div>${escapeHtml(b.start_date)} &rarr; ${escapeHtml(b.end_date)}</div>
              <small style="color:var(--text-subtle);">${b.total_days} day(s)</small>
            </td>
            <td>
              <strong>${formatMoney(b.total_amount)}</strong>
              ${extraFee > 0 ? `<div style="font-size:0.78rem; color:var(--danger);">+ ${formatMoney(extraFee)} fees</div>` : ""}
            </td>
            <td><span class="badge badge-${escapeHtml(b.booking_status)}">${escapeHtml(b.booking_status)}</span></td>
            <td>
              <span class="badge badge-${escapeHtml(b.payment_status || "pending")}">${escapeHtml(b.payment_status || "pending")}</span>
              <div style="font-size:0.78rem; color:var(--text-subtle); text-transform:uppercase;">${escapeHtml(b.payment_method || "")}</div>
            </td>
            <td class="actions-cell">${actionsHtml}</td>
          </tr>
        `;
      })
      .join("");
  }

  function renderPaymentsTable() {
    if (!paymentsBody) return;
    const statusVal = paymentFilter ? paymentFilter.value : "";
    const rows = statusVal
      ? cachedPayments.filter((p) => p.payment_status === statusVal)
      : cachedPayments;

    if (!rows.length) {
      paymentsBody.innerHTML = `<tr><td colspan="7" class="empty-state">No payment records found.</td></tr>`;
      return;
    }

    paymentsBody.innerHTML = rows
      .map(
        (p) => `
        <tr>
          <td><code>${escapeHtml(p.transaction_ref)}</code></td>
          <td>#${p.booking_id}</td>
          <td>${escapeHtml(p.brand)} ${escapeHtml(p.model)}</td>
          <td><strong>${formatMoney(p.amount)}</strong></td>
          <td style="text-transform:uppercase;">${escapeHtml(p.payment_method)}</td>
          <td><span class="badge badge-${escapeHtml(p.payment_status)}">${escapeHtml(p.payment_status)}</span></td>
          <td>${escapeHtml(p.paid_at || p.created_at)}</td>
        </tr>
      `
      )
      .join("");
  }

  function updateBookingKpis() {
    const totalEl = document.getElementById("custTotalBookings");
    const subEl = document.getElementById("custUpcomingSub");
    const compEl = document.getElementById("custCompletedBookings");
    if (!totalEl) return;

    const upcoming = cachedBookings.filter((b) => ["pending", "confirmed", "active"].includes(b.booking_status)).length;
    const completed = cachedBookings.filter((b) => b.booking_status === "completed").length;
    totalEl.textContent = cachedBookings.length;
    if (subEl) subEl.textContent = `Active/Pending: ${upcoming}`;
    if (compEl) compEl.textContent = completed;
  }

  function updatePaymentKpis() {
    const paid = cachedPayments.filter((p) => p.payment_status === "paid").reduce((s, p) => s + Number(p.amount || 0), 0);
    const pending = cachedPayments.filter((p) => p.payment_status === "pending").reduce((s, p) => s + Number(p.amount || 0), 0);
    const refunded = cachedPayments.filter((p) => p.payment_status === "refunded").reduce((s, p) => s + Number(p.amount || 0), 0);

    const custPaidEl = document.getElementById("custTotalPaid");
    const custPendingSub = document.getElementById("custPendingPaySub");
    if (custPaidEl) custPaidEl.textContent = formatMoney(paid);
    if (custPendingSub) custPendingSub.textContent = `Pending: ${formatMoney(pending)}`;

    const sumPaid = document.getElementById("paySummaryPaid");
    const sumPending = document.getElementById("paySummaryPending");
    const sumRefunded = document.getElementById("paySummaryRefunded");
    if (sumPaid) sumPaid.textContent = formatMoney(paid);
    if (sumPending) sumPending.textContent = formatMoney(pending);
    if (sumRefunded) sumRefunded.textContent = formatMoney(refunded);
  }

  async function loadBookings() {
    if (!bookingsBody) return;
    try {
      const data = await apiRequest("/api/bookings");
      cachedBookings = data.bookings || [];
      updateBookingKpis();
      renderBookingsTable();
    } catch (err) {
      bookingsBody.innerHTML = `<tr><td colspan="7" class="empty-state">${escapeHtml(err.message)}</td></tr>`;
    }
  }

  async function loadPayments() {
    if (!paymentsBody && !document.getElementById("custTotalPaid")) return;
    try {
      const data = await apiRequest("/api/payments");
      cachedPayments = data.payments || [];
      updatePaymentKpis();
      renderPaymentsTable();
    } catch (err) {
      if (paymentsBody) {
        paymentsBody.innerHTML = `<tr><td colspan="7" class="empty-state">${escapeHtml(err.message)}</td></tr>`;
      }
    }
  }

  if (bookingFilter) {
    bookingFilter.addEventListener("change", renderBookingsTable);
  }

  if (paymentFilter) {
    paymentFilter.addEventListener("change", renderPaymentsTable);
  }

  if (bookingsBody) {
    bookingsBody.addEventListener("click", (e) => {
      const cancelBtn = e.target.closest(".js-cancel-btn");
      if (cancelBtn) {
        document.getElementById("cancelBookingId").value = cancelBtn.dataset.id;
        document.getElementById("cancelReason").value = "";
        openModal("cancelModal");
        return;
      }

      const reviewBtn = e.target.closest(".js-review-btn");
      if (reviewBtn) {
        document.getElementById("reviewBookingId").value = reviewBtn.dataset.id;
        document.getElementById("reviewVehicleLabel").textContent = `Booking #${reviewBtn.dataset.id} - ${reviewBtn.dataset.vehicle}`;
        document.getElementById("reviewRating").value = "5";
        document.getElementById("reviewComment").value = "";
        openModal("reviewModal");
      }
    });
  }

  if (cancelForm) {
    cancelForm.addEventListener("submit", async (e) => {
      e.preventDefault();
      const bookingId = document.getElementById("cancelBookingId").value;
      const reason = document.getElementById("cancelReason").value;
      const submitBtn = document.getElementById("cancelSubmitBtn");
      setButtonLoading(submitBtn, true, "Cancelling...");
      try {
        await apiRequest(`/api/bookings/${bookingId}/cancel`, {
          method: "POST",
          body: JSON.stringify({ reason }),
        });
        closeModal("cancelModal");
        showToast(`Booking #${bookingId} cancelled.`, "success");
        await Promise.all([loadBookings(), loadPayments()]);
      } catch (err) {
        showToast(err.message, "error");
      } finally {
        setButtonLoading(submitBtn, false);
      }
    });
  }

  if (reviewForm) {
    reviewForm.addEventListener("submit", async (e) => {
      e.preventDefault();
      const bookingId = Number(document.getElementById("reviewBookingId").value);
      const rating = Number(document.getElementById("reviewRating").value);
      const comment = document.getElementById("reviewComment").value;
      const submitBtn = document.getElementById("reviewSubmitBtn");
      setButtonLoading(submitBtn, true, "Submitting...");
      try {
        await apiRequest("/api/reviews", {
          method: "POST",
          body: JSON.stringify({ booking_id: bookingId, rating, comment }),
        });
        closeModal("reviewModal");
        showToast("Review submitted! Thank you.", "success");
        await loadBookings();
      } catch (err) {
        showToast(err.message, "error");
      } finally {
        setButtonLoading(submitBtn, false);
      }
    });
  }

  loadBookings();
  loadPayments();
});
