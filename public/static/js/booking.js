// Shows only free days and times, and keeps the summary beside the form up to date.
"use strict";

const picker = document.querySelector("[data-times]");
const form = picker.closest("form");
const who = form.querySelector("select[name=professional_id]");
const days = [...picker.querySelectorAll("input[name=scheduled_date]")];
const slots = [...picker.querySelectorAll("input[name=slot]")];
let times = JSON.parse(picker.querySelector("script").textContent);

const chosen = (inputs) => inputs.find((input) => input.checked && !input.disabled);

function refresh() {
  const free = times[who?.value || "0"] || {};
  for (const day of days) {
    day.disabled = !free[day.value]?.length;
    if (day.disabled) day.checked = false;
  }
  const day = chosen(days);
  for (const slot of slots) {
    slot.disabled = day ? !free[day.value].includes(slot.value) : false;
    if (slot.disabled) slot.checked = false;
  }
  picker.querySelector("[data-no-times]").hidden = days.some((input) => !input.disabled);
  showSummary();
}

function show(name, text) {
  const place = form.querySelector(`[data-show=${name}]`);
  if (place && text) place.textContent = text;
}

function showSummary() {
  const job = form.querySelector("input[name=package_id]:checked");
  const day = chosen(days);
  const slot = chosen(slots);
  show("job", job?.dataset.label);
  show("price", job?.dataset.price);
  show("when", day ? `${day.dataset.label}${slot ? `, ${slot.value}` : ""}` : "Pick a day and time");
  if (who) show("who", who.value === "0" ? "Whoever is free" : who.selectedOptions[0].text.split(",")[0]);
}

// A different PIN code means different people and times.
async function loadArea(pin) {
  const response = await fetch(`/api/v1/availability?service_id=${form.dataset.booking}&pin=${pin}`);
  if (!response.ok) return;
  const area = await response.json();
  times = area.times;
  const before = who.value;
  who.length = 1;
  for (const person of area.professionals) {
    const rating = person.rating ? `${person.rating} out of 5` : "no reviews yet";
    who.add(new Option(`${person.name}, ${rating}`, person.id));
  }
  who.value = [...who.options].some((option) => option.value === before) ? before : "0";
  form.querySelector("[data-nobody]").hidden = area.professionals.length > 0;
  refresh();
}

form.addEventListener("change", (event) => {
  if (event.target.name === "pin_code" && form.dataset.booking && event.target.validity.valid) {
    loadArea(event.target.value);
  } else {
    refresh();
  }
});
refresh();
