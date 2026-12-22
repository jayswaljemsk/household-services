// Small helpers on top of plain HTML. Every page also works without this file.
"use strict";

// Ask before actions that cannot be undone.
const dialog = document.getElementById("confirm-dialog");
let waitingForm = null;

document.addEventListener("submit", (event) => {
  const form = event.target;
  if (form.dataset.confirm && form !== waitingForm && dialog?.showModal) {
    event.preventDefault();
    waitingForm = form;
    dialog.querySelector("[data-text]").textContent = form.dataset.confirm;
    dialog.querySelector("[data-yes]").textContent = form.dataset.yes || "Yes, continue";
    dialog.returnValue = "";
    dialog.showModal();
    return;
  }
  // Stop a double click from sending the same form twice.
  for (const button of form.querySelectorAll("button[type=submit]")) {
    if (form.method === "post") setTimeout(() => (button.disabled = true));
  }
});

dialog?.addEventListener("close", () => {
  const form = waitingForm;
  if (dialog.returnValue === "yes") form.requestSubmit();
  waitingForm = null;
});

// Coming back with the back button must not leave buttons switched off.
window.addEventListener("pageshow", () => {
  for (const button of document.querySelectorAll("button[type=submit]")) button.disabled = false;
});

// The two password boxes must match.
const repeat = document.querySelector("input[name=repeat]");
if (repeat) {
  const first = repeat.form.querySelector("input[name=password], input[name=new]");
  const check = () =>
    repeat.setCustomValidity(
      repeat.value && repeat.value !== first.value ? "The two passwords do not match." : "",
    );
  repeat.addEventListener("input", check);
  first.addEventListener("input", check);
}

// Check the size of a file before sending it.
for (const input of document.querySelectorAll("input[type=file][data-max-bytes]")) {
  input.addEventListener("change", () => {
    const file = input.files[0];
    const tooBig = file && file.size > Number(input.dataset.maxBytes);
    input.setCustomValidity(tooBig ? "This file is bigger than 2 MB." : "");
    input.reportValidity();
  });
}

// Show card numbers in groups of four.
const card = document.querySelector("input[name=card_number]");
card?.addEventListener("input", () => {
  const digits = card.value.replace(/\D/g, "").slice(0, 16);
  card.value = digits.replace(/(\d{4})(?=\d)/g, "$1 ");
});

// Let people check the password they typed.
for (const input of document.querySelectorAll("input[type=password]")) {
  const box = document.createElement("div");
  const button = document.createElement("button");
  box.className = "with-button";
  button.type = "button";
  button.textContent = "Show";
  button.setAttribute("aria-label", "Show password");
  input.replaceWith(box);
  box.append(input, button);
  button.addEventListener("click", () => {
    const show = input.type === "password";
    input.type = show ? "text" : "password";
    button.textContent = show ? "Hide" : "Show";
    button.setAttribute("aria-label", show ? "Hide password" : "Show password");
  });
}

// After a rejected form, start at the first field that needs fixing.
document.querySelector("[aria-invalid=true]")?.focus();
