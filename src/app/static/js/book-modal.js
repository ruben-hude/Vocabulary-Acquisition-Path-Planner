// Fenêtre de description d'un livre (4e de couverture + couverture).
// Usage : window.BookModal.open(bookId), ou n'importe quel élément avec
// l'attribut data-book-id="..." devient cliquable automatiquement.
(() => {
  const cache = new Map();
  let overlay = null;
  let lastFocused = null;
  let currentId = null;

  function el(tag, className, text) {
    const e = document.createElement(tag);
    if (className) e.className = className;
    if (text !== undefined && text !== null) e.textContent = text;
    return e;
  }

  function normalizeId(id) {
    const match = /^(?:book_)?(\d+)(?:\.txt)?$/.exec(String(id ?? "").trim());
    return match ? match[1] : null;
  }

  async function fetchBook(id) {
    if (cache.has(id)) return cache.get(id);
    const request = fetch(`/api/book-info/${encodeURIComponent(id)}`).then(async response => {
      const payload = await response.json();
      if (!response.ok) throw new Error(payload.detail || `Erreur ${response.status}`);
      return payload;
    });
    cache.set(id, request);
    request.catch(() => cache.delete(id));
    return request;
  }

  function buildOverlay() {
    overlay = el("div", "book-modal-overlay");
    overlay.hidden = true;
    overlay.addEventListener("click", event => {
      if (event.target === overlay) close();
    });

    const dialog = el("div", "book-modal");
    dialog.setAttribute("role", "dialog");
    dialog.setAttribute("aria-modal", "true");
    dialog.setAttribute("aria-labelledby", "book-modal-title");

    const closeButton = el("button", "book-modal-close", "×");
    closeButton.type = "button";
    closeButton.setAttribute("aria-label", "Fermer");
    closeButton.addEventListener("click", close);

    const body = el("div", "book-modal-body");
    dialog.append(closeButton, body);
    overlay.append(dialog);
    document.body.append(overlay);

    document.addEventListener("keydown", event => {
      if (event.key === "Escape" && !overlay.hidden) close();
    });
  }

  function coverElement(book) {
    const placeholder = () => el("div", "book-modal-cover book-modal-cover-empty", book.title);
    if (!book.cover_url) return placeholder();
    const img = el("img", "book-modal-cover");
    img.src = book.cover_url;
    img.alt = `Couverture de ${book.title}`;
    img.onerror = () => img.replaceWith(placeholder());
    return img;
  }

  function render(book) {
    const body = overlay.querySelector(".book-modal-body");
    const info = el("div", "book-modal-info");
    const title = el("h2", "book-modal-title", book.title);
    title.id = "book-modal-title";
    info.append(title, el("p", "book-modal-author", book.author));

    const meta = [];
    if (book.date) meta.push(`Première publication : ${book.date}`);
    if (book.word_count) meta.push(`${Number(book.word_count).toLocaleString("fr-FR")} mots`);
    if (meta.length) info.append(el("p", "book-modal-meta", meta.join(" · ")));

    info.append(el("h3", "book-modal-subtitle", "Résumé"));
    info.append(el(
      "p",
      "book-modal-description",
      book.description || "Aucune description disponible pour ce livre."
    ));

    if (book.gutenberg_id) {
      const link = el("a", "book-modal-link", "Voir sur Project Gutenberg");
      link.href = `https://www.gutenberg.org/ebooks/${encodeURIComponent(book.gutenberg_id)}`;
      link.target = "_blank";
      link.rel = "noopener";
      info.append(link);
    }

    body.replaceChildren(coverElement(book), info);
  }

  // Dans une iframe de la même origine (page Exploration), on ouvre la fenêtre
  // dans la page parente pour qu'elle couvre tout l'écran.
  function parentModal() {
    try {
      if (window.parent !== window && window.parent.BookModal) return window.parent.BookModal;
    } catch (error) {
      // Origine différente : on garde une fenêtre locale.
    }
    return null;
  }

  async function open(rawId) {
    const id = normalizeId(rawId);
    if (id === null) return;
    const host = parentModal();
    if (host) {
      host.open(id);
      return;
    }
    if (!overlay) buildOverlay();
    currentId = id;
    lastFocused = document.activeElement;
    overlay.querySelector(".book-modal-body").replaceChildren(
      el("p", "book-modal-status", "Chargement du livre…")
    );
    overlay.hidden = false;
    document.body.classList.add("book-modal-open");
    overlay.querySelector(".book-modal-close").focus();

    try {
      const book = await fetchBook(id);
      if (currentId === id) render(book);
    } catch (error) {
      console.error(`Unable to load book ${id}:`, error);
      if (currentId === id) {
        overlay.querySelector(".book-modal-body").replaceChildren(
          el("p", "book-modal-status", `Impossible de charger le livre : ${error.message}`)
        );
      }
    }
  }

  function close() {
    if (!overlay) return;
    overlay.hidden = true;
    currentId = null;
    document.body.classList.remove("book-modal-open");
    if (lastFocused && typeof lastFocused.focus === "function") lastFocused.focus();
  }

  function installClickHandler(root) {
    root.addEventListener("click", event => {
      const target = event.target.closest?.("[data-book-id]");
      if (!target) return;
      event.preventDefault();
      event.stopPropagation();
      window.BookModal.open(target.getAttribute("data-book-id"));
    }, true);
    root.addEventListener("keydown", event => {
      if (event.key !== "Enter" && event.key !== " ") return;
      const target = event.target.closest?.("[data-book-id]");
      if (!target) return;
      event.preventDefault();
      window.BookModal.open(target.getAttribute("data-book-id"));
    });
  }

  // Rend un élément cliquable pour ouvrir la fiche du livre.
  function attach(element, bookId) {
    const id = normalizeId(bookId);
    if (!element || id === null) return element;
    element.setAttribute("data-book-id", id);
    element.classList.add("book-link");
    if (!element.hasAttribute("tabindex")) element.setAttribute("tabindex", "0");
    element.setAttribute("title", "Voir la description du livre");
    return element;
  }

  // Petit bouton ⓘ à placer à côté d'un titre déjà cliquable (ex. résultats de recherche).
  function infoButton(bookId, title) {
    const button = el("button", "book-info-button", "i");
    button.type = "button";
    button.setAttribute("aria-label", `Voir la description de ${title ?? "ce livre"}`);
    attach(button, bookId);
    return button;
  }

  window.BookModal = { open, close, attach, infoButton };
  installClickHandler(document);
})();
