/*
  claim_form.js - Instant feedback on the "Report a claim" form.

  IMPORTANT: this is for convenience only. The server (validation.py)
  checks everything again, because anyone can turn JavaScript off or send
  data directly to the server.

  How it works:
    1. RULES holds one checking function per field. Each returns an error
       message (text) or "" (empty text = valid). They mirror validation.py.
    2. When a field loses focus ("blur"), we check that one field.
    3. When the form is submitted, we check ALL fields. If any fail, we stop
       the submission with event.preventDefault() and focus the first problem.
*/

document.addEventListener("DOMContentLoaded", function () {
  const form = document.getElementById("claim-form");
  if (!form) {
    return;  // not on the claim form page
  }

  // Limits are passed from Python through data-* attributes on the <form>,
  // so the numbers are defined in ONE place (validation.py).
  const DESCRIPTION_MIN = Number(form.dataset.descriptionMin);
  const DESCRIPTION_MAX = Number(form.dataset.descriptionMax);
  const MAX_AGE_DAYS = Number(form.dataset.maxAgeDays);

  // Same patterns as validation.py
  const EMAIL_PATTERN = /^[^@\s]+@[^@\s]+\.[A-Za-z]{2,}$/;
  const PHONE_PATTERN = /^\+?[0-9 ()\-]+$/;
  const TIME_PATTERN = /^([01][0-9]|2[0-3]):[0-5][0-9]$/;
  const REGISTRATION_PATTERN = /^[A-Za-z0-9 \-]+$/;
  const NAME_PATTERN = /^[\p{L} '.\-]+$/u;   // \p{L} = any letter, in any language
  const REPORT_REFERENCE_PATTERN = /^[A-Za-z0-9][A-Za-z0-9 \/\-]*$/;
  const REPORT_REFERENCE_MAX = 30;

  const todayText = formatDateForInput(new Date());
  // Stop the date picker offering future dates.
  document.getElementById("incident_date").max = todayText;

  // ----- The rules ---------------------------------------------------------
  const RULES = {
    full_name: function (value) {
      if (value === "") return "Please enter your full name.";
      if (value.length < 2) return "Your name must be at least 2 characters long.";
      if (value.length > 100) return "Your name must be 100 characters or fewer.";
      if (!NAME_PATTERN.test(value)) return "Your name can only contain letters, spaces, hyphens and apostrophes.";
      return "";
    },
    email: function (value) {
      if (value === "") return "Please enter your email address.";
      if (!EMAIL_PATTERN.test(value)) return "Please enter a valid email address, for example name@example.com.";
      return "";
    },
    phone: function (value) {
      if (value === "") return "Please enter your phone number.";
      const digitCount = (value.match(/[0-9]/g) || []).length;
      if (!PHONE_PATTERN.test(value) || digitCount < 7 || digitCount > 15) {
        return "Please enter a valid phone number (7-15 digits; you may use +, spaces, hyphens and brackets).";
      }
      return "";
    },
    incident_date: function (value) {
      if (value === "") return "Please enter the date of the incident.";
      if (!/^\d{4}-\d{2}-\d{2}$/.test(value)) return "Please enter a valid date (YYYY-MM-DD).";
      // Dates in YYYY-MM-DD format can be compared as text: "2026-01-05" < "2026-02-01".
      if (value > todayText) return "The incident date cannot be in the future.";
      const oldestAllowed = new Date();
      oldestAllowed.setDate(oldestAllowed.getDate() - MAX_AGE_DAYS);
      if (value < formatDateForInput(oldestAllowed)) return "This demo only accepts incidents from the last 12 months.";
      return "";
    },
    incident_time: function (value) {
      if (value === "") return "Please enter the approximate time of the incident.";
      if (!TIME_PATTERN.test(value)) return "Please enter a valid time in 24-hour format (HH:MM).";
      return "";
    },
    incident_location: function (value) {
      if (value === "") return "Please describe where the incident happened.";
      if (value.length < 3) return "Please give a little more detail about the location.";
      return "";
    },
    incident_type: function (value) {
      if (value === "") return "Please choose the type of incident.";
      return "";
    },
    description: function (value) {
      if (value === "") return "Please describe what happened.";
      if (value.length < DESCRIPTION_MIN) return "Please write at least " + DESCRIPTION_MIN + " characters so the summary is useful.";
      if (value.length > DESCRIPTION_MAX) return "The description must be " + DESCRIPTION_MAX + " characters or fewer (currently " + value.length + ").";
      return "";
    },
    vehicle_make: function (value) {
      return value === "" ? "Please enter the vehicle make." : "";
    },
    vehicle_model: function (value) {
      return value === "" ? "Please enter the vehicle model." : "";
    },
    vehicle_registration: function (value) {
      if (value === "") return "Please enter the vehicle registration.";
      if (value.length < 2 || value.length > 10) return "The registration must be between 2 and 10 characters.";
      if (!REGISTRATION_PATTERN.test(value)) return "The registration can only contain letters, numbers, spaces and hyphens.";
      return "";
    },
    other_vehicle_involved: requireRadio("Please tell us whether another vehicle was involved."),
    anyone_injured: requireRadio("Please tell us whether anyone was injured."),
    police_reported: requireRadio("Please tell us whether the accident was reported to the police or Traffic Department."),
    // Optional: an empty box is fine, but anything typed must look like a report number.
    police_report_reference: function (value) {
      if (value === "") return "";
      if (value.length > REPORT_REFERENCE_MAX) return "The report number must be " + REPORT_REFERENCE_MAX + " characters or fewer.";
      if (!REPORT_REFERENCE_PATTERN.test(value)) return "The report number can only contain letters, numbers, spaces, slashes and hyphens.";
      return "";
    },
    cover_type: requireRadio("Please tell us what kind of cover the policy has."),
    responsibility: function (value) {
      if (value === "") return "Please tell us who was found responsible.";
      // The same cross-check as validation.py: no other vehicle means no other driver.
      if (value === "other_driver" && getFieldValue("other_vehicle_involved") === "no") {
        return "You said no other vehicle was involved, so it can't be the other driver. Please check both answers.";
      }
      return "";
    },
  };

  // ----- Helpers -----------------------------------------------------------

  // Returns a rule function for a Yes/No question.
  // (A function that makes functions: each call remembers its own message.)
  function requireRadio(message) {
    return function (value) {
      return value === "" ? message : "";
    };
  }

  // Read a field's current value as trimmed text.
  function getFieldValue(fieldName) {
    const field = form.elements[fieldName];
    // For radio buttons, form.elements gives a RadioNodeList whose .value
    // is the value of the checked option ("" if none is checked).
    return (field.value || "").trim();
  }

  // Show or clear the error message for one field.
  function showFieldError(fieldName, message) {
    const wrapper = form.querySelector('[data-field="' + fieldName + '"]');
    const errorBox = form.querySelector('[data-error-for="' + fieldName + '"]');
    const errorText = errorBox.querySelector("span");
    const inputs = wrapper.querySelectorAll("input, select, textarea");

    if (message) {
      wrapper.classList.add("field--invalid");
      errorText.textContent = message;  // textContent never interprets HTML (safe)
      errorBox.hidden = false;
      inputs.forEach(function (input) { input.setAttribute("aria-invalid", "true"); });
    } else {
      wrapper.classList.remove("field--invalid");
      errorText.textContent = "";
      errorBox.hidden = true;
      inputs.forEach(function (input) { input.removeAttribute("aria-invalid"); });
    }
  }

  // Check one field; returns true if it is valid.
  function validateField(fieldName) {
    const message = RULES[fieldName](getFieldValue(fieldName));
    showFieldError(fieldName, message);
    return message === "";
  }

  // ----- Event listeners ---------------------------------------------------

  // 1. Check each field when the user leaves it.
  Object.keys(RULES).forEach(function (fieldName) {
    const field = form.elements[fieldName];
    const inputs = field instanceof RadioNodeList ? Array.from(field) : [field];
    inputs.forEach(function (input) {
      const eventName = input.type === "radio" ? "change" : "blur";
      input.addEventListener(eventName, function () {
        validateField(fieldName);
      });
      // If the field already shows an error, re-check while typing so the
      // message disappears as soon as the problem is fixed.
      input.addEventListener("input", function () {
        if (input.closest(".field--invalid")) {
          validateField(fieldName);
        }
      });
    });
  });

  // 2. Live character counter for the description.
  const description = document.getElementById("description");
  const counter = form.querySelector("[data-char-count]");
  const counterBox = document.getElementById("description-counter");
  description.addEventListener("input", function () {
    counter.textContent = description.value.length;
    counterBox.classList.toggle("char-counter--over", description.value.length > DESCRIPTION_MAX);
  });

  // 3. Show the "call 999" warning as soon as someone answers "Yes" to injuries.
  const injuryAlert = form.querySelector("[data-injury-alert]");
  Array.from(form.elements["anyone_injured"]).forEach(function (radio) {
    radio.addEventListener("change", function () {
      injuryAlert.hidden = getFieldValue("anyone_injured") !== "yes";
    });
  });

  // 3b. Changing "another vehicle?" can make the responsibility answer wrong
  // (or right again), so re-check it if it has been answered.
  Array.from(form.elements["other_vehicle_involved"]).forEach(function (radio) {
    radio.addEventListener("change", function () {
      if (getFieldValue("responsibility") !== "") {
        validateField("responsibility");
      }
    });
  });

  // 4. Check everything on submit.
  form.addEventListener("submit", function (event) {
    let firstInvalidField = null;

    Object.keys(RULES).forEach(function (fieldName) {
      const isValid = validateField(fieldName);
      if (!isValid && firstInvalidField === null) {
        firstInvalidField = fieldName;
      }
    });

    if (firstInvalidField !== null) {
      event.preventDefault();  // stop the form being sent
      const field = form.elements[firstInvalidField];
      const focusTarget = field instanceof RadioNodeList ? field[0] : field;
      focusTarget.focus();
      focusTarget.scrollIntoView({ behavior: "smooth", block: "center" });
      return;
    }

    // Valid: disable the button so a double-click can't submit twice.
    const submitButton = form.querySelector("[data-submit-button]");
    submitButton.disabled = true;
    submitButton.textContent = "Submitting…";
  });

  // 5. If the server sent the form back with errors, move focus to the summary.
  const serverSummary = document.getElementById("form-summary");
  if (serverSummary) {
    serverSummary.focus();
  }
});


// Turn a JavaScript Date into "YYYY-MM-DD" using the user's LOCAL date.
function formatDateForInput(date) {
  const year = date.getFullYear();
  const month = String(date.getMonth() + 1).padStart(2, "0");  // months start at 0!
  const day = String(date.getDate()).padStart(2, "0");
  return year + "-" + month + "-" + day;
}
