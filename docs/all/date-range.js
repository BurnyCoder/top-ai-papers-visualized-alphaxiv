// Native date inputs expose calendar days in ISO order regardless of the visitor's locale.
// https://developer.mozilla.org/en-US/docs/Web/HTML/Reference/Elements/input/date
const dayCode = iso => Number(iso.replaceAll("-", ""));

export function paperDay(iso) {
  if (!iso) return 0;
  const time = Date.parse(iso);
  if (!Number.isFinite(time) || new Date(time).toISOString().slice(0, 10) !== iso) return 0;
  return dayCode(iso);
}

export function installDateRange(onChange, prepareDates) {
  const year = document.getElementById("year"), panel = document.getElementById("dateRange");
  const from = document.getElementById("dateFrom"), to = document.getElementById("dateTo");
  const feedback = document.getElementById("dateFeedback"), retry = document.getElementById("retryDates");
  let first = 0, last = 0, edit = 0, loading, ready = !prepareDates;

  function reset() {
    ++edit;
    first = last = 0;
    from.value = to.value = "";
    from.removeAttribute("aria-invalid");
    to.removeAttribute("aria-invalid");
    panel.hidden = retry.hidden = true;
    feedback.textContent = "";
  }

  async function update() {
    if (year.value !== "custom") {
      reset();
      onChange();
      return;
    }
    const ticket = ++edit;
    panel.hidden = false;
    retry.hidden = true;
    const lower = dayCode(from.value), upper = dayCode(to.value);
    const reversed = upper > 0 && lower > upper;
    from.setAttribute("aria-invalid", String(from.validity.badInput || reversed));
    to.setAttribute("aria-invalid", String(to.validity.badInput || reversed));
    if (reversed || from.validity.badInput || to.validity.badInput) {
      feedback.textContent = (reversed ? "From must be on or before To." : "Enter a complete date.") +
        " Showing the last valid range.";
      return;
    }
    // Keep the applied interval while data is in flight. Only the latest valid edit may replace it.
    if ((lower || upper) && !ready) {
      feedback.textContent = "Loading publication dates… Showing the previous selection.";
      try {
        loading ??= prepareDates().then(() => { ready = true; }).finally(() => { loading = null; });
        await loading;
      } catch {
        if (ticket === edit) {
          feedback.textContent = "Publication dates could not be loaded. Showing the previous selection.";
          retry.hidden = false;
        }
        return;
      }
    }
    if (ticket !== edit) return;
    feedback.textContent = "";
    first = lower;
    last = upper;
    onChange();
  }

  year.addEventListener("change", update);
  from.addEventListener("input", update);
  to.addEventListener("input", update);
  retry.addEventListener("click", update);
  return {
    reset,
    get year() { return year.value === "custom" ? "" : year.value; },
    get bounded() { return Boolean(first || last); },
    includes(day) { return (!first && !last) || (day > 0 && day >= first && (!last || day <= last)); },
  };
}
