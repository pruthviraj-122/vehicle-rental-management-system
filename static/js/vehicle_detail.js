/* Vehicle detail page: live date validation, price summary, availability check, and booking submission */

document.addEventListener("DOMContentLoaded", () => {
  const bookingForm = document.getElementById("bookingForm");
  if (!bookingForm) return;

  const vehicleId = bookingForm.dataset.vehicleId;
  const vehicleStatus = bookingForm.dataset.vehicleStatus || "available";
  const dailyRate = Number(bookingForm.dataset.dailyRate || 0);
  const startInput = document.getElementById("bookingStartDate");
  const endInput = document.getElementById("bookingEndDate");
  const summaryDays = document.getElementById("summaryDays");
  const summaryTotal = document.getElementById("summaryTotal");
  const banner = document.getElementById("availabilityBanner");
  const submitBtn = document.getElementById("bookSubmitBtn");

  function setBanner(message, variant) {
    if (!banner) return;
    banner.textContent = message;
    banner.className = `alert alert-${variant}`;
    banner.style.display = "block";
  }

  async function refreshAvailability() {
    const startVal = startInput.value;
    const endVal = endInput.value;
    const days = calculateInclusiveDays(startVal, endVal);

    if (days <= 0) {
      summaryDays.textContent = "Invalid dates";
      summaryTotal.textContent = "$0.00";
      setBanner("End date must be on or after start date.", "danger");
      if (submitBtn) submitBtn.disabled = true;
      return false;
    }

    summaryDays.textContent = `${days} day(s)`;
    summaryTotal.textContent = formatMoney(days * dailyRate);

    if (vehicleStatus !== "available") {
      if (submitBtn) submitBtn.disabled = true;
      return false;
    }

    setBanner("Checking live availability...", "info");
    if (submitBtn) submitBtn.disabled = true;

    try {
      const data = await apiRequest(
        `/api/vehicles/${vehicleId}/availability?start_date=${encodeURIComponent(startVal)}&end_date=${encodeURIComponent(endVal)}`
      );
      summaryDays.textContent = `${data.total_days} day(s)`;
      summaryTotal.textContent = formatMoney(data.total_amount);

      if (data.available) {
        setBanner(data.reason, "success");
        if (submitBtn) submitBtn.disabled = false;
        return true;
      }
      setBanner(data.reason, "warning");
      if (submitBtn) submitBtn.disabled = true;
      return false;
    } catch (err) {
      setBanner(err.message, "danger");
      if (submitBtn) submitBtn.disabled = true;
      return false;
    }
  }

  startInput.addEventListener("change", () => {
    if (endInput.value < startInput.value) {
      endInput.value = startInput.value;
    }
    endInput.min = startInput.value;
    refreshAvailability();
  });

  endInput.addEventListener("change", refreshAvailability);

  refreshAvailability();

  bookingForm.addEventListener("submit", async (e) => {
    e.preventDefault();
    if (!submitBtn) return;

    const days = calculateInclusiveDays(startInput.value, endInput.value);
    if (days <= 0) {
      showToast("Please select valid rental dates.", "error");
      return;
    }

    submitBtn.disabled = true;
    const originalText = submitBtn.textContent;
    submitBtn.textContent = "Processing...";

    try {
      const payload = {
        vehicle_id: Number(vehicleId),
        start_date: startInput.value,
        end_date: endInput.value,
        pickup_location: document.getElementById("pickupLocation").value,
        payment_method: document.getElementById("paymentMethod").value,
        notes: document.getElementById("bookingNotes").value,
      };
      const res = await apiRequest("/api/bookings", {
        method: "POST",
        body: JSON.stringify(payload),
      });
      showToast(`Booking #${res.booking.booking_id} created! Redirecting to dashboard...`, "success");
      setTimeout(() => {
        window.location.href = "/dashboard";
      }, 900);
    } catch (err) {
      showToast(err.message, "error");
      submitBtn.disabled = false;
      submitBtn.textContent = originalText;
      refreshAvailability();
    }
  });
});
