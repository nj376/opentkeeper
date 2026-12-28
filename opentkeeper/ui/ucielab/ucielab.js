/* U-CIE Labs UI. Optional: every component of ucielab.css works without it, except toasts and modal dialogs
   (and <dialog popover> in a web view that does not know popovers, such as the one of pywebview).
   Copyright (c) 2026 Philippe Buschini. Distributed under the license of the application that embeds it. */
(() => {
  "use strict";
  const root = document.documentElement;
  const set = (name, value) => value ? root.dataset[name] = value : delete root.dataset[name];
  let box = null;

  window.UCIELab = {
    // "light", "dark", "paper", or nothing for the theme of the system. Remembering it is up to the application.
    theme: (name) => set("theme", name),
    // "large", "larger", or nothing.
    size: (name) => set("size", name),

    // <span data-i18n="key">, <button data-i18n-label="key">; {name} in a text is replaced by params.name.
    translate(texts, language) {
      root.lang = language;
      const t = (key, params = {}) => (texts[key] ?? key).replace(/\{(\w+)\}/g, (all, name) => params[name] ?? all);
      for (const el of document.querySelectorAll("[data-i18n]")) el.textContent = t(el.dataset.i18n);
      for (const el of document.querySelectorAll("[data-i18n-label]")) el.setAttribute("aria-label", t(el.dataset.i18nLabel));
      return t;
    },

    // A message goes away by itself; an error, given with the label of its close button, stays until closed.
    toast(text, { error = false, close = "Fermer" } = {}) {
      if (!box) {
        box = document.createElement("div");
        box.className = "toasts";
        box.setAttribute("aria-live", "polite");
      }
      // Outside an open modal dialog, nothing can be clicked.
      const parent = [...document.querySelectorAll("dialog:modal")].pop() ?? document.body;
      if (box.parentNode !== parent) parent.append(box);
      // The same message again takes the place of the first one, it does not pile up.
      for (const old of box.children) if (old.dataset.text === text) old.remove();
      const toast = document.createElement("div");
      toast.dataset.text = text;
      toast.className = error ? "toast err" : "toast";
      toast.append(text);
      if (error) {
        toast.setAttribute("role", "alert");
        const button = document.createElement("button");
        button.type = "button";
        button.className = "tool";
        button.setAttribute("aria-label", close);
        button.textContent = "×";
        button.addEventListener("click", () => toast.remove());
        toast.append(button);
      } else setTimeout(() => toast.remove(), 6000);
      box.append(toast);
      return toast;
    },
  };

  // <button popovertarget="id"> needs no script, but the web view of pywebview does not know popovers:
  // there, the same <dialog popover> opens as a modal dialog.
  if (!("popover" in HTMLElement.prototype)) document.addEventListener("click", (event) => {
    const button = event.target.closest("[popovertarget]");
    if (!button) return;
    const dialog = document.getElementById(button.getAttribute("popovertarget"));
    const action = button.getAttribute("popovertargetaction");
    if (dialog.open) { if (action !== "show") dialog.close(); return; }
    if (action === "hide") return;
    button.closest("dialog")?.close();
    dialog.showModal();
  });

  // <button data-dialog="id"> opens a modal dialog; data-close, or a click beside it, closes it.
  document.addEventListener("click", (event) => {
    const opener = event.target.closest("[data-dialog]");
    if (opener) document.getElementById(opener.dataset.dialog).showModal();
    else if (event.target.closest("[data-close]")) event.target.closest("dialog").close();
    else if (event.target.matches("dialog:modal") && outside(event)) event.target.close();
  });
  // The padding of a dialog is the dialog itself too.
  function outside({ target, clientX: x, clientY: y }) {
    const r = target.getBoundingClientRect();
    return x < r.left || x > r.right || y < r.top || y > r.bottom;
  }
  // A closed dialog must not take an unread message with it ("close" does not bubble).
  document.addEventListener("close", (event) => {
    if (box && event.target.contains(box)) document.body.append(box);
  }, true);
})();
