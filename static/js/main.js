/*
  main.js - Small behaviours used on every page.

  Pattern used throughout: we find elements by a data-* attribute
  (e.g. data-menu-toggle) instead of by CSS class. Classes are for styling;
  data attributes say "JavaScript uses this element". Keeping them separate
  means renaming a CSS class can't accidentally break the JavaScript.
*/

// "DOMContentLoaded" fires once the HTML has been fully read by the browser,
// so every element we look for actually exists.
document.addEventListener("DOMContentLoaded", function () {
  setUpMobileMenu();
  setUpFlashMessages();
  setUpConfirmDialogs();
  setUpAutoSubmitSelects();
  setUpCopyButtons();
});


// --- Mobile navigation drawer --------------------------------------------
function setUpMobileMenu() {
  const toggleButton = document.querySelector("[data-menu-toggle]");
  const sidebar = document.getElementById("sidebar");
  const backdrop = document.querySelector("[data-menu-backdrop]");
  if (!toggleButton || !sidebar || !backdrop) {
    return;
  }

  function openMenu() {
    sidebar.classList.add("sidebar--open");
    backdrop.hidden = false;
    toggleButton.setAttribute("aria-expanded", "true");
  }

  function closeMenu() {
    sidebar.classList.remove("sidebar--open");
    backdrop.hidden = true;
    toggleButton.setAttribute("aria-expanded", "false");
  }

  toggleButton.addEventListener("click", function () {
    const isOpen = sidebar.classList.contains("sidebar--open");
    if (isOpen) {
      closeMenu();
    } else {
      openMenu();
    }
  });

  // Clicking the dark overlay or pressing Escape closes the menu.
  backdrop.addEventListener("click", closeMenu);
  document.addEventListener("keydown", function (event) {
    if (event.key === "Escape") {
      closeMenu();
    }
  });
}


// --- Flash messages: close button ------------------------------------------
function setUpFlashMessages() {
  const closeButtons = document.querySelectorAll("[data-dismiss-flash]");
  closeButtons.forEach(function (button) {
    button.addEventListener("click", function () {
      // closest() walks up the HTML tree to find the surrounding message box.
      const message = button.closest(".flash");
      message.remove();
    });
  });
}


// --- "Are you sure?" dialogs for dangerous forms --------------------------
function setUpConfirmDialogs() {
  const formsNeedingConfirmation = document.querySelectorAll("form[data-confirm]");
  formsNeedingConfirmation.forEach(function (form) {
    form.addEventListener("submit", function (event) {
      const question = form.dataset.confirm;  // reads data-confirm="..."
      if (!window.confirm(question)) {
        event.preventDefault();  // the user clicked "Cancel": don't submit
      }
    });
  });
}


// --- Dropdown filters that submit as soon as you pick an option -------------
function setUpAutoSubmitSelects() {
  const selects = document.querySelectorAll("select[data-auto-submit]");
  selects.forEach(function (select) {
    select.addEventListener("change", function () {
      select.form.submit();
    });
  });
}


// --- Copy-to-clipboard buttons ---------------------------------------------
function setUpCopyButtons() {
  const copyButtons = document.querySelectorAll("[data-copy-target]");
  copyButtons.forEach(function (button) {
    button.addEventListener("click", function () {
      const target = document.getElementById(button.dataset.copyTarget);
      const textToCopy = target.textContent.trim();
      const originalLabel = button.textContent;

      // navigator.clipboard returns a Promise: .then runs on success,
      // .catch runs if the browser refuses (e.g. no permission).
      navigator.clipboard.writeText(textToCopy)
        .then(function () {
          button.textContent = "Copied!";
        })
        .catch(function () {
          button.textContent = "Select and copy manually";
        })
        .finally(function () {
          setTimeout(function () { button.textContent = originalLabel; }, 2000);
        });
    });
  });
}
