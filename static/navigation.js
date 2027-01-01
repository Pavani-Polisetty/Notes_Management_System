const navigationToggle = document.querySelector(".nav-toggle");
const primaryNavigation = document.querySelector("#primary-navigation");
const navigationBackdrop = document.querySelector(".nav-backdrop");
const logoutTrigger = document.querySelector(".logout-trigger");
const logoutDialog = document.querySelector("#logout-dialog");

function setNavigationOpen(isOpen) {
  navigationToggle.setAttribute("aria-expanded", String(isOpen));
  primaryNavigation.classList.toggle("is-open", isOpen);
  navigationBackdrop.classList.toggle("is-visible", isOpen);
  document.body.classList.toggle("nav-open", isOpen);
}

navigationToggle.addEventListener("click", () => {
  const isOpen = navigationToggle.getAttribute("aria-expanded") === "true";
  setNavigationOpen(!isOpen);
});

primaryNavigation.querySelectorAll("a").forEach((link) => {
  link.addEventListener("click", () => setNavigationOpen(false));
});

navigationBackdrop.addEventListener("click", () => setNavigationOpen(false));

document.addEventListener("keydown", (event) => {
  if (event.key === "Escape") {
    setNavigationOpen(false);
    document.querySelectorAll(".note-card-menu[open]").forEach((menu) => {
      menu.removeAttribute("open");
    });
  }
});

document.addEventListener("click", (event) => {
  if (!(event.target instanceof Element)) {
    return;
  }

  document.querySelectorAll(".note-card-menu[open]").forEach((menu) => {
    if (!menu.contains(event.target)) {
      menu.removeAttribute("open");
    }
  });
});

window.addEventListener("resize", () => {
  if (window.innerWidth > 900) {
    setNavigationOpen(false);
  }
});

if (logoutTrigger && logoutDialog instanceof HTMLDialogElement) {
  logoutTrigger.addEventListener("click", (event) => {
    event.preventDefault();
    logoutDialog.showModal();
  });

  logoutDialog.addEventListener("click", (event) => {
    if (event.target === logoutDialog) {
      logoutDialog.close();
    }
  });
}
