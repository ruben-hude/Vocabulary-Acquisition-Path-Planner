(() => {
  // ---------- Adresses de l'API (à vérifier dans /docs) ----------
  const API = {
    profile: "/api/profile",
    readBooks: "/api/read-books",
    books: "/api/books",
    book: "/api/book",
    path: "/api/coverage-path",
  };

  let booksById = new Map();
  let currentProfile = null;
  let currentTargetTitle = "aucun";
  let readBookIds = new Set();
  let selectedSourceBookId = "";
  let selectedTargetBookId = "";
  let selectedReadBookId = "";
  let selectedExplorationBookId = "";

  // ---------- Traductions : l'API envoie de l'anglais, la page est en français ----------
  const MONTHS_SHORT = {
    January: "Janv.", February: "Févr.", March: "Mars", April: "Avr.", May: "Mai", June: "Juin",
    July: "Juil.", August: "Août", September: "Sept.", October: "Oct.", November: "Nov.", December: "Déc.",
  };
  const MONTHS_LONG = {
    January: "janvier", February: "février", March: "mars", April: "avril", May: "mai", June: "juin",
    July: "juillet", August: "août", September: "septembre", October: "octobre", November: "novembre", December: "décembre",
  };
  const STEP_CLASS = { read: "done", in_progress: "current", upcoming: "", target: "cible" };
  const STEP_LABEL = { read: "Lu", in_progress: "En cours", upcoming: "À venir" };

  // ---------- Outils ----------
  const fmt = n => n.toLocaleString("fr-FR");
  const normalizeBookId = id => {
    const match = /^(?:book_)?(\d+)(?:\.txt)?$/.exec(String(id));
    return match ? match[1] : String(id);
  };
  const normalizeSearchText = text => String(text ?? "")
    .normalize("NFD")
    .replace(/[\u0300-\u036f]/g, "")
    .toLowerCase();
  const dateFR = iso => new Date(iso + "T12:00:00")
    .toLocaleDateString("fr-FR", { day: "numeric", month: "short", year: "numeric" });
  const memberSinceFR = text => {            // "June 2026" → "juin 2026"
    const [month, year] = text.split(" ");
    return `${MONTHS_LONG[month] ?? month} ${year ?? ""}`.trim();
  };

  function el(tag, className, text) {
    const e = document.createElement(tag);
    if (className) e.className = className;
    if (text !== undefined) e.textContent = text;   // textContent : pas d'injection de HTML
    return e;
  }

  // Rend un titre cliquable : ouvre la fenêtre de description du livre (js/book-modal.js)
  function bookLink(element, bookId) {
    return window.BookModal ? window.BookModal.attach(element, bookId) : element;
  }

  async function getJSON(url) {
    const response = await fetch(url);
    if (!response.ok) throw new Error(`${url} → erreur ${response.status}`);
    return response.json();
  }

  function showError(message) {
    const banner = el("div", "", message);
    banner.style.cssText = "position:fixed;top:0;left:0;right:0;padding:10px;background:#d65a5a;color:#fff;text-align:center;font-weight:500;z-index:10";
    document.body.prepend(banner);
  }

  function renderExplorationBook(book, similarity) {
    const details = document.querySelector("#exploration-book-details");
    const status = document.querySelector("#exploration-book-status");
    const metadata = [
      el("p", "exploration-book-meta", `Auteur : ${book.author}`),
    ];
    if (book.date !== null && book.date !== undefined) {
      metadata.push(el("p", "exploration-book-meta", `Première publication : ${book.date}`));
    }

    details.replaceChildren(
      bookLink(el("h2", "exploration-book-title", book.name), book.id),
      ...metadata,
      el("p", "exploration-book-similarity",
        `Vocabulaire connu : ${(similarity * 100).toFixed(1)} %`)
    );
    details.hidden = false;
    status.hidden = true;
  }

  async function showExplorationBook(bookId, similarity) {
    const status = document.querySelector("#exploration-book-status");
    const details = document.querySelector("#exploration-book-details");
    selectedExplorationBookId = bookId;
    status.textContent = "Chargement des informations du livre…";
    status.hidden = false;
    details.hidden = true;

    try {
      const book = await getJSON(`${API.book}/${encodeURIComponent(bookId)}`);
      if (selectedExplorationBookId !== bookId) {
        return;
      }
      renderExplorationBook(book, similarity);
    } catch (error) {
      console.error(`Unable to load book ${bookId}:`, error);
      if (selectedExplorationBookId === bookId) {
        status.textContent = `Impossible de charger les informations : ${error.message}`;
      }
    }
  }

  // Bloc de remplacement quand un livre n'a pas de couverture
  function coverPlaceholder(title) {
    const d = el("div", "", title);
    d.style.cssText = "width:175px;height:260px;border-radius:8px;flex-shrink:0;" +
      "background:linear-gradient(90deg,#d1bdf2,#8c6ecc);color:#fff;font-weight:700;" +
      "font-size:20px;line-height:1.25;display:flex;align-items:center;" +
      "justify-content:center;text-align:center;padding:0 14px";
    return d;
  }

  // ---------- Profil : identité, niveau, pastille ----------
  function renderProfile(p, targetTitle) {
    currentProfile = p;
    currentTargetTitle = targetTitle;
    document.querySelector("#profil .user-name").textContent = p.name;
    document.querySelector("#profil .avatar").textContent =
      Array.from(p.name.trim())[0]?.toLocaleUpperCase("fr-FR") ?? "?";
    document.querySelector("#profil .user-info").textContent =
      `Membre depuis ${memberSinceFR(p.member_since)}  ·  ${p.nb_read_books} livres lus`;
    document.querySelector(".niveau-badge").textContent = p.level;
    document.querySelector(".niveau .known-words").textContent = `${fmt(p.known_words)} mots connus`;
    document.querySelectorAll(".chip-vocab").forEach(c => {
      c.textContent = `Niveau ${p.level}  ·  ${fmt(p.known_words)} mots connus  ·  Objectif : ${targetTitle}`;
    });
    document.querySelector("#parcours .depart small").textContent = `${fmt(p.known_words)} mots`;
    document.querySelector("#parcours .depart em").textContent = p.level;
    renderCurve(p.history);
  }

  function prepareProfileEditor() {
    if (!currentProfile) return;
    document.querySelector("#profile-name").value = currentProfile.name;
    document.querySelector("#profile-edit-status").textContent = "";
  }

  async function saveProfileName(event) {
    event.preventDefault();
    const input = document.querySelector("#profile-name");
    const status = document.querySelector("#profile-edit-status");
    const button = document.querySelector("#profile-form button[type='submit']");
    button.disabled = true;
    status.textContent = "";

    try {
      const response = await fetch(API.profile, {
        method: "PUT",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ name: input.value }),
      });
      const result = await response.json();
      if (!response.ok) {
        throw new Error(result.detail || `Erreur ${response.status}`);
      }

      renderProfile(result, currentTargetTitle);
      location.hash = "#profil";
    } catch (error) {
      console.error("Unable to update the profile name:", error);
      status.textContent = `Échec de la mise à jour : ${error.message}`;
    } finally {
      button.disabled = false;
    }
  }

  // ---------- Courbe du vocabulaire ----------
  function renderCurve(history) {
    if (!history.length) return;
    const MIN = 1000, MAX = 5000;      // valeurs de l'axe vertical
    const TOP = 12, BOTTOM = 222;      // positions en pixels de 5 000 et de 1 000
    const X0 = 124, X1 = 1104;         // premier et dernier point
    const n = history.length;
    const x = i => (n === 1 ? X1 : X0 + (i * (X1 - X0)) / (n - 1));
    const y = v => BOTTOM - ((Math.min(Math.max(v, MIN), MAX) - MIN) * (BOTTOM - TOP)) / (MAX - MIN);
    const points = history.map((h, i) => [x(i), y(h.known_words)]);
    const last = points[n - 1];

    document.querySelector("#curve-line").setAttribute("points", points.map(p => p.join(",")).join(" "));
    document.querySelector("#curve-area").setAttribute("d",
      "M" + points.map(p => p.join(" ")).join(" L") + ` L${last[0]} ${BOTTOM} L${points[0][0]} ${BOTTOM} Z`);

    const NS = "http://www.w3.org/2000/svg";
    document.querySelector("#curve-points").replaceChildren(...points.slice(0, -1).map(([cx, cy]) => {
      const c = document.createElementNS(NS, "circle");
      c.setAttribute("cx", cx); c.setAttribute("cy", cy); c.setAttribute("r", 5);
      return c;
    }));
    const dot = document.querySelector("#curve-last");
    dot.setAttribute("cx", last[0]); dot.setAttribute("cy", last[1]);

    // Étiquettes : on supprime les anciennes et on recrée
    const curve = document.querySelector(".courbe");
    curve.querySelectorAll(".mois, .val-depart, .tooltip").forEach(e => e.remove());
    history.forEach((h, i) => {
      const m = el("span", "mois", MONTHS_SHORT[h.month] ?? h.month);
      m.style.left = x(i) + "px";
      curve.appendChild(m);
    });
    const first = el("span", "val-depart", fmt(history[0].known_words));
    first.style.cssText = `left:${points[0][0]}px;top:${points[0][1] - 28}px;transform:translateX(-50%)`;
    const bubble = el("span", "tooltip", `${fmt(history[n - 1].known_words)} mots`);
    bubble.style.cssText = `left:${last[0]}px;top:${last[1] - 44}px;transform:translateX(-50%)`;
    curve.append(first, bubble);
  }

  // ---------- Derniers livres lus ----------
  function enrichReadBooks(books) {
    return books.map(book => {
      const catalogBook = booksById.get(normalizeBookId(book.id));
      return catalogBook
        ? { ...book, title: catalogBook.title, author: catalogBook.author }
        : book;
    });
  }

  function renderReadBooks(books) {
    const enrichedBooks = enrichReadBooks(books);
    document.querySelector(".livres").replaceChildren(...enrichedBooks.slice(0, 3).map(b => {
      const card = el("article", "livre");
      let cover;
      if (b.cover_url) {
        cover = el("img");
        cover.src = b.cover_url;
        cover.alt = `Couverture de ${b.title}`;
        cover.onerror = () => cover.replaceWith(coverPlaceholder(b.title));   // image introuvable
      } else {
        cover = coverPlaceholder(b.title);
      }
      const info = el("div", "livre-infos");
      info.append(
        bookLink(el("h3", "", b.title), b.id),
        el("div", "auteur muted", `${b.author}  ·  ${b.level}`),
        el("div", "date muted", `Terminé le ${dateFR(b.completed_at)}`),
        el("span", "pill", `+ ${fmt(b.learned_words)} mots appris`)
      );
      bookLink(cover, b.id);
      card.append(cover, info);
      return card;
    }));
  }

  function renderReadHistory(books) {
    const sortedBooks = enrichReadBooks(books).sort((a, b) =>
      b.completed_at.localeCompare(a.completed_at) || a.title.localeCompare(b.title, "fr")
    );
    const list = document.querySelector("#read-history-list");
    const emptyMessage = document.querySelector("#read-history-empty");
    document.querySelector("#read-history-count").textContent =
      `${sortedBooks.length} livre${sortedBooks.length > 1 ? "s" : ""}`;
    emptyMessage.hidden = sortedBooks.length > 0;
    list.replaceChildren(...sortedBooks.map(book => {
      const item = el("article", "read-history-item");
      const info = el("div", "read-history-info");
      info.append(
        bookLink(el("strong", "", book.title), book.id),
        el("span", "", book.author)
      );
      const meta = el("div", "read-history-meta");
      const date = el("time", "read-history-date", `Lu le ${dateFR(book.completed_at)}`);
      date.dateTime = book.completed_at;
      meta.append(date, el("span", "pill", `+ ${fmt(book.learned_words)} mots appris`));
      item.append(info, meta);
      return item;
    }));
  }

  // ---------- Chemin en cours ----------
  function createPathStep(step, index) {
    const row = el("div", ("etape " + (STEP_CLASS[step.status] ?? "")).trim());
    const marker = el("div", "repere", String(index + 1));
    const text = el("div", "etape-texte");
    text.append(
      bookLink(el("strong", "", step.title), step.id),
      el(
        "span",
        "",
        step.coverage === null
          ? `${step.author}  ·  Livre de départ`
          : `${step.author}  ·  Couverture depuis l’étape précédente : ${(step.coverage * 100).toFixed(1)} %`
      )
    );
    const end = step.status === "target"
      ? el("span", "tag-cible", "Livre cible")
      : el("span", "statut", STEP_LABEL[step.status] ?? step.status);
    row.append(marker, text, end);
    return row;
  }

  function renderPath(path) {
    const card = document.querySelector("#profil .chemin");
    const pathSteps = path?.steps ?? [];
    if (!path) {
      card.querySelector("h2").textContent = "Aucun parcours calculé";
      card.querySelector(".meta").textContent = "Choisis un livre de départ et une cible.";
      card.querySelector(".prog-labels span:last-child").textContent = "—";
      card.querySelector(".barre > div").style.width = "0%";
      card.querySelector(".etapes").replaceChildren();
      return;
    }

    const edgeCount = Math.max(0, pathSteps.length - 1);
    card.querySelector("h2").textContent =
      `De ${path.source_title} vers ${path.target_title}`;
    card.querySelector(".meta").textContent =
      `${edgeCount} transition${edgeCount === 1 ? "" : "s"}  ·  couverture minimale ${(path.minimum_coverage * 100).toFixed(1)} %`;
    card.querySelector(".prog-labels span:last-child").textContent =
      `${(path.minimum_coverage * 100).toFixed(1)} %`;
    card.querySelector(".prog-labels span:first-child").textContent =
      "Couverture minimale";
    card.querySelector(".barre > div").style.width =
      `${path.minimum_coverage * 100}%`;

    card.querySelector(".etapes").replaceChildren(
      ...pathSteps.map(createPathStep)
    );
  }

  function renderWorkflowSteps(paths, sourceId, targetId) {
    const results = document.querySelector("#path-results");
    results.replaceChildren(...paths.map((path, index) => {
      const button = el("button", "path-candidate");
      button.type = "button";
      button.setAttribute("aria-pressed", "false");
      const hops = Math.max(0, path.book_ids.length - 1);
      button.append(
        el("strong", "", `Parcours ${index + 1} · ${hops} transition${hops === 1 ? "" : "s"}`),
        el("span", "", `Seuil minimal : ${(path.minimum_coverage * 100).toFixed(1)} %`)
      );
      button.addEventListener("click", () => {
        results.querySelectorAll(".path-candidate").forEach(candidate =>
          candidate.setAttribute("aria-pressed", String(candidate === button))
        );
        const model = makePathModel(path, sourceId, targetId);
        renderPath(model);
        setPathStatus(
          `Parcours ${index + 1} sélectionné · couverture minimale ${(path.minimum_coverage * 100).toFixed(1)} %.`
        );
      });
      return button;
    }));

    if (paths.length > 0) {
      results.querySelector(".path-candidate").click();
    }
  }

  function populateBookControls(catalog, readBooks) {
    booksById = new Map(catalog.map(book => [String(book.id), book]));
    readBookIds = new Set(readBooks.map(book => normalizeBookId(book.id)));

    document.querySelector("#source-book-search").disabled = false;
    document.querySelector("#source-book-search-status").textContent =
      "Saisis un titre ou un auteur pour rechercher.";
    document.querySelector("#target-book-search").disabled = false;
    document.querySelector("#target-book-search-status").textContent =
      "Saisis un titre ou un auteur pour rechercher.";
    document.querySelector("#read-book-search").disabled = false;
    document.querySelector("#read-book-search-status").textContent =
      "Saisis un titre ou un auteur pour rechercher.";
    updateReadBookAction();
  }

  function findBooksMatchingQuery(query) {
    const normalizedQuery = normalizeSearchText(query.trim());
    if (!normalizedQuery) {
      return [];
    }

    return [...booksById.values()]
      .filter(book => normalizeSearchText(`${book.title} ${book.author}`).includes(normalizedQuery))
      .sort((a, b) => a.title.localeCompare(b.title, "fr"));
  }

  function createBookSearchResult(book, onSelect, isRead = null) {
    const item = el("li", "book-info-row");
    const button = el("button", "book-search-result");
    button.type = "button";
    const readStatus = isRead === null ? "" : isRead ? "déjà marqué comme lu" : "non lu";
    button.setAttribute("aria-label", `${book.title}, ${book.author}${readStatus ? `, ${readStatus}` : ""}`);

    const copy = el("span", "book-search-result-copy");
    copy.append(el("strong", "", book.title), el("span", "", book.author));
    button.append(copy);
    if (isRead !== null) {
      const state = el("span", `book-search-result-state${isRead ? " is-read" : ""}`, isRead ? "Déjà lu" : "Non lu");
      button.append(state);
    }
    button.addEventListener("click", onSelect);
    item.append(button);
    if (window.BookModal) item.append(window.BookModal.infoButton(book.id, book.title));
    return item;
  }

  function renderBookSearchResults(query, resultsId, statusId, onSelect, showReadState = false) {
    const normalizedQuery = normalizeSearchText(query.trim());
    const results = document.querySelector(`#${resultsId}`);
    const searchStatus = document.querySelector(`#${statusId}`);
    if (!normalizedQuery) {
      results.replaceChildren();
      results.hidden = true;
      searchStatus.textContent = "Saisis un titre ou un auteur pour rechercher.";
      return;
    }

    const matches = findBooksMatchingQuery(query);
    const visibleMatches = matches.slice(0, 8);
    results.replaceChildren(...visibleMatches.map(book =>
      createBookSearchResult(
        book,
        () => onSelect(book),
        showReadState ? readBookIds.has(normalizeBookId(book.id)) : null
      )
    ));
    results.hidden = visibleMatches.length === 0;

    if (matches.length === 0) {
      searchStatus.textContent = "Aucun livre trouvé. Essaie un autre titre ou auteur.";
    } else if (matches.length > visibleMatches.length) {
      searchStatus.textContent = `${visibleMatches.length} résultats affichés sur ${matches.length}. Affine ta recherche.`;
    } else {
      searchStatus.textContent = `${matches.length} résultat${matches.length > 1 ? "s" : ""}.`;
    }
  }

  function clearPathResults() {
    renderPath(null);
    document.querySelector("#path-results").replaceChildren();
  }

  function selectSourceBook(book) {
    selectedSourceBookId = String(book.id);
    document.querySelector("#source-book-results").hidden = true;
    document.querySelector("#source-book-search-status").textContent =
      `Livre de départ sélectionné : ${book.title} — ${book.author}.`;
    clearPathResults();
    setPathStatus("Clique sur « Calculer le chemin » pour lancer la recherche.");
    document.querySelector("#calculate-path").focus();
  }

  function selectTargetBook(book) {
    selectedTargetBookId = String(book.id);
    document.querySelector("#target-book-results").hidden = true;
    document.querySelector("#target-book-search-status").textContent =
      `Livre cible sélectionné : ${book.title} — ${book.author}.`;
    clearPathResults();
    setPathStatus("Clique sur « Calculer le chemin » pour lancer le calcul.");
    document.querySelector("#calculate-path").focus();
  }

  function selectReadBook(book) {
    selectedReadBookId = String(book.id);
    document.querySelector("#read-book-results").hidden = true;
    document.querySelector("#read-book-search-status").textContent =
      `Livre sélectionné : ${book.title} — ${book.author}.`;
    updateReadBookAction();
    document.querySelector("#toggle-read-book").focus();
  }

  function updateReadBookAction() {
    const bookId = selectedReadBookId;
    const button = document.querySelector("#toggle-read-book");
    const status = document.querySelector("#read-state-status");
    status.style.color = "";
    if (!bookId) {
      button.disabled = true;
      button.textContent = "Marquer comme lu";
      status.textContent = "Recherche un livre et sélectionne un résultat.";
      return;
    }

    const isRead = readBookIds.has(bookId);
    const book = booksById.get(bookId);
    button.disabled = false;
    button.textContent = isRead ? "Annuler le marquage" : "Marquer comme lu";
    status.textContent = `${book.title} : ${isRead
      ? "ce livre est marqué comme lu dans l’historique."
      : "ce livre n’est pas marqué comme lu."}`;
  }

  function makePathModel(path, sourceId, targetId) {
    const source = booksById.get(sourceId);
    const target = booksById.get(targetId);
    return {
      source_title: source?.title ?? `book_${sourceId}`,
      target_title: target?.title ?? `book_${targetId}`,
      minimum_coverage: path.minimum_coverage,
      steps: path.book_ids.map((bookId, index) => {
        const book = booksById.get(String(bookId));
        return {
          id: String(bookId),
          title: book?.title ?? `book_${bookId}`,
          author: book?.author ?? "Project Gutenberg",
          coverage: index === 0 ? null : path.coverages[index - 1],
          status: index === path.book_ids.length - 1
            ? "target"
            : index === 0
              ? "in_progress"
              : "upcoming",
        };
      }),
    };
  }

  function setPathStatus(message, isError = false) {
    const status = document.querySelector("#path-status");
    status.textContent = message;
    status.style.color = isError ? "var(--red)" : "var(--on-surface-variant)";
  }

  async function calculatePath() {
    const sourceId = selectedSourceBookId;
    const targetId = selectedTargetBookId;
    if (!sourceId) {
      setPathStatus("Choisis d’abord un livre de départ.", true);
      return;
    }
    if (!targetId) {
      setPathStatus("Choisis d’abord un livre cible.", true);
      return;
    }

    const button = document.querySelector("#calculate-path");
    const k = Number(document.querySelector("#path-count").value);
    if (!Number.isInteger(k) || k < 1 || k > 10) {
      setPathStatus("Le nombre de parcours doit être compris entre 1 et 10.", true);
      return;
    }
    const minCoveragePercent = Number(
      document.querySelector("#path-threshold").value
    );
    if (
      !Number.isFinite(minCoveragePercent) ||
      minCoveragePercent < 0 ||
      minCoveragePercent > 100
    ) {
      setPathStatus("La couverture minimale doit être comprise entre 0 et 100 %.", true);
      return;
    }
    const minCoverage = minCoveragePercent / 100;
    button.disabled = true;
    setPathStatus("Recherche des parcours sur le graphe pré-calculé…");

    try {
      const response = await fetch(
        `${API.path}/${encodeURIComponent(sourceId)}/${encodeURIComponent(targetId)}?k=${k}&min_coverage=${minCoverage}`
      );
      const result = await response.json();
      if (!response.ok) {
        throw new Error(result.detail || `Erreur ${response.status}`);
      }
      if (!Array.isArray(result.paths)) {
        throw new Error("Réponse inattendue de l’API de parcours.");
      }

      if (result.paths.length === 0) {
        clearPathResults();
        setPathStatus(
          `Aucun chemin ne respecte le seuil de couverture minimale de ${minCoveragePercent} %.`
        );
        return;
      }

      renderWorkflowSteps(result.paths, sourceId, targetId);
      setPathStatus(
        `${result.paths.length} parcours trouvé${result.paths.length === 1 ? "" : "s"} ; sélectionne celui qui te convient.`
      );
    } catch (error) {
      console.error("Unable to calculate the reading path:", error);
      setPathStatus(`Échec du calcul : ${error.message}`, true);
    } finally {
      button.disabled = false;
    }
  }

  async function toggleReadBook() {
    const bookId = selectedReadBookId;
    if (!bookId) {
      return;
    }

    const isRead = readBookIds.has(bookId);
    const button = document.querySelector("#toggle-read-book");
    button.disabled = true;
    try {
      const response = await fetch(`${API.readBooks}/${encodeURIComponent(bookId)}`, {
        method: isRead ? "DELETE" : "PUT",
      });
      const result = await response.json();
      if (!response.ok) {
        throw new Error(result.detail || `Erreur ${response.status}`);
      }

      if (result.is_read) readBookIds.add(bookId);
      else readBookIds.delete(bookId);

      const [profile, readBooks] = await Promise.all([
        getJSON(API.profile),
        getJSON(API.readBooks),
      ]);
      readBookIds = new Set(readBooks.map(book => normalizeBookId(book.id)));
      const target = booksById.get(selectedTargetBookId);
      renderProfile(profile, target?.title ?? "aucun");
      renderReadBooks(readBooks);
      renderReadHistory(readBooks);
      updateReadBookAction();
      document.querySelector("#read-state-status").textContent =
        `${result.is_read ? "Livre marqué comme lu" : "Marquage annulé"} ; les parcours source-cible ne dépendent pas de l’historique.`;
    } catch (error) {
      console.error("Unable to update the reading state:", error);
      document.querySelector("#read-state-status").textContent =
        `Échec de la mise à jour : ${error.message}`;
      document.querySelector("#read-state-status").style.color = "var(--red)";
    } finally {
      updateReadBookAction();
    }
  }

  // ---------- Lancement ----------
  async function init() {
    try {
      const [profile, readBooks, catalogData] = await Promise.all([
        getJSON(API.profile),
        getJSON(API.readBooks),
        getJSON(API.books),
      ]);
      populateBookControls(catalogData.books, readBooks);
      renderProfile(profile, "aucun");
      if (location.hash === "#modifier-profil") prepareProfileEditor();
      renderReadBooks(readBooks);
      renderReadHistory(readBooks);
      renderPath(null);
    } catch (error) {
      console.error(error);
      showError("Impossible de charger les données : l'API est-elle lancée ?");
    }
  }

  document.querySelector("#source-book-search").addEventListener("input", event => {
    selectedSourceBookId = "";
    clearPathResults();
    setPathStatus("Choisis un livre de départ puis lance le calcul.");
    renderBookSearchResults(
      event.target.value,
      "source-book-results",
      "source-book-search-status",
      selectSourceBook
    );
  });
  document.querySelector("#target-book-search").addEventListener("input", event => {
    selectedTargetBookId = "";
    clearPathResults();
    setPathStatus("Choisis un livre cible puis lance le calcul.");
    renderBookSearchResults(
      event.target.value,
      "target-book-results",
      "target-book-search-status",
      selectTargetBook
    );
  });
  document.querySelector("#read-book-search").addEventListener("input", event => {
    selectedReadBookId = "";
    updateReadBookAction();
    renderBookSearchResults(
      event.target.value,
      "read-book-results",
      "read-book-search-status",
      selectReadBook,
      true
    );
  });
  document.querySelector("#toggle-read-book").addEventListener("click", toggleReadBook);
  document.querySelector("#calculate-path").addEventListener("click", calculatePath);
  document.querySelector("#profile-form").addEventListener("submit", saveProfileName);
  window.addEventListener("hashchange", () => {
    if (location.hash === "#modifier-profil") prepareProfileEditor();
  });
  window.addEventListener("message", event => {
    const iframe = document.querySelector("#exploration .exploration-map iframe");
    if (
      !iframe ||
      event.origin !== window.location.origin ||
      event.source !== iframe.contentWindow ||
      !event.data ||
      event.data.type !== "exploration-book-selected"
    ) {
      return;
    }

    const bookId = String(event.data.bookId ?? "");
    const similarity = event.data.similarity;
    if (
      !/^\d+$/.test(bookId) ||
      typeof similarity !== "number" ||
      !Number.isFinite(similarity) ||
      similarity < 0 ||
      similarity > 1
    ) {
      return;
    }

    void showExplorationBook(bookId, similarity);
  });

  init();
})();
