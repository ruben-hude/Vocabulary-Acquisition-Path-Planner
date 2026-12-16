const status = document.querySelector("#graph-status");
const errorPanel = document.querySelector("#graph-error");
if (!window.d3) {
  const message = "La bibliothèque D3.js n’a pas pu être chargée.";
  status.textContent = "Le graphe n’a pas pu être chargé.";
  errorPanel.textContent = message;
  errorPanel.hidden = false;
  throw new Error(message);
}

const svg = d3.select("#coverage-graph");
const viewport = svg.append("g").attr("class", "viewport");
const linkLayer = viewport.append("g");
const pathLayer = viewport.append("g");
const nodeLayer = viewport.append("g");
const width = 1600;
const height = 1000;
const NEIGHBOR_LIMIT = 5;

const searchInput = document.querySelector("#book-search");
const searchResults = document.querySelector("#search-results");
const emptyDetails = document.querySelector("#empty-details");
const bookDetails = document.querySelector("#book-details");
const outgoingList = document.querySelector("#outgoing-list");
const incomingList = document.querySelector("#incoming-list");
const profilePathButton = document.querySelector("#profile-path-button");
const profilePathStatus = document.querySelector("#profile-path-status");
const profilePathList = document.querySelector("#profile-path-list");

let books = [];
let bookById = new Map();
let outgoingById = new Map();
let incomingById = new Map();
let selectedBookId = null;
let linkSelection = null;
let nodeSelection = null;
let profilePathRequestToken = 0;

const zoom = d3.zoom()
  .scaleExtent([0.25, 8])
  .on("zoom", event => viewport.attr("transform", event.transform));

svg.call(zoom).on("dblclick.zoom", null);

async function fetchJson(path, options) {
  const response = await fetch(path, options);
  const payload = await response.json();
  if (!response.ok) {
    const detailMessage = Array.isArray(payload.detail)
      ? payload.detail.map(issue => {
        const message = typeof issue?.msg === "string"
          ? issue.msg
          : JSON.stringify(issue);
        const location = Array.isArray(issue?.loc)
          ? issue.loc.slice(1).join(".")
          : "";
        return location ? `${location}: ${message}` : message;
      }).join("; ")
      : typeof payload.detail === "string"
        ? payload.detail
        : "";
    throw new Error(detailMessage || `Request failed (${response.status})`);
  }
  return payload;
}

function nodeRadius(book) {
  const degree = outgoingById.get(book.id)?.length ?? 0;
  return Math.min(8, 2.5 + Math.sqrt(degree) * 0.45);
}

function createAdjacency(bookIds, links) {
  const outgoing = new Map(bookIds.map(id => [id, []]));
  const incoming = new Map(bookIds.map(id => [id, []]));

  for (const link of links) {
    const source = String(link.source);
    const target = String(link.target);
    const coverage = Number(link.coverage);
    if (
      !outgoing.has(source) ||
      !incoming.has(target) ||
      source === target ||
      !Number.isFinite(coverage) ||
      coverage <= 0 ||
      coverage > 1
    ) {
      throw new Error("Le graphe directionnel contient une arête invalide.");
    }
    outgoing.get(source).push({ id: target, coverage });
    incoming.get(target).push({ id: source, coverage });
  }

  const sortByCoverage = (a, b) =>
    b.coverage - a.coverage || a.id.localeCompare(b.id);
  for (const neighbors of outgoing.values()) neighbors.sort(sortByCoverage);
  for (const neighbors of incoming.values()) neighbors.sort(sortByCoverage);
  return { outgoing, incoming };
}

function updateSelection() {
  const outgoingIds = new Set(
    (outgoingById.get(selectedBookId) ?? []).map(neighbor => neighbor.id)
  );
  const incomingIds = new Set(
    (incomingById.get(selectedBookId) ?? []).map(neighbor => neighbor.id)
  );

  nodeSelection
    .classed("selected", book => book.id === selectedBookId)
    .classed(
      "neighbor",
      book => outgoingIds.has(book.id) || incomingIds.has(book.id)
    )
    .classed(
      "dimmed",
      book => selectedBookId !== null &&
        book.id !== selectedBookId &&
        !outgoingIds.has(book.id) &&
        !incomingIds.has(book.id)
    );

  linkSelection
    .classed(
      "active",
      link => selectedBookId !== null &&
        (link.source.id === selectedBookId || link.target.id === selectedBookId)
    )
    .classed(
      "dimmed",
      link => selectedBookId !== null &&
        link.source.id !== selectedBookId &&
        link.target.id !== selectedBookId
    );
}

function renderNeighborList(list, neighbors) {
  list.replaceChildren();
  for (const neighbor of neighbors) {
    const book = bookById.get(neighbor.id);
    const item = document.createElement("li");
    const button = document.createElement("button");
    const title = document.createElement("strong");
    const score = document.createElement("span");
    title.textContent = book.title;
    score.textContent = `${(neighbor.coverage * 100).toFixed(1)} % de couverture · ID ${book.id}`;
    button.append(title, score);
    button.addEventListener("click", () => focusBook(neighbor.id));
    item.append(button);
    list.append(item);
  }
}

function renderDetails(bookId) {
  if (bookId !== selectedBookId) clearProfilePath();
  selectedBookId = bookId;
  if (bookId === null) {
    emptyDetails.hidden = false;
    bookDetails.hidden = true;
    updateSelection();
    return;
  }

  const book = bookById.get(bookId);
  const outgoing = outgoingById.get(bookId) ?? [];
  const incoming = incomingById.get(bookId) ?? [];
  document.querySelector("#book-title").textContent = book.title;
  document.querySelector("#book-author").textContent = book.author || "Auteur inconnu";
  document.querySelector("#book-id").textContent = `Identifiant : ${book.id}`;
  document.querySelector("#transition-count").textContent =
    `${outgoing.length} sorties · ${incoming.length} entrées affichées`;
  renderNeighborList(outgoingList, outgoing);
  renderNeighborList(incomingList, incoming);
  emptyDetails.hidden = true;
  bookDetails.hidden = false;
  updateSelection();
}

function edgePath(link) {
  const source = link.source;
  const target = link.target;
  const dx = target.x - source.x;
  const dy = target.y - source.y;
  const distance = Math.hypot(dx, dy);
  if (distance < 1) return "";

  const unitX = dx / distance;
  const unitY = dy / distance;
  const sourceRadius = nodeRadius(source);
  const targetRadius = nodeRadius(target) + 7;
  const startX = source.x + unitX * sourceRadius;
  const startY = source.y + unitY * sourceRadius;
  const endX = target.x - unitX * targetRadius;
  const endY = target.y - unitY * targetRadius;
  const direction = source.id.localeCompare(target.id) < 0 ? 1 : -1;
  const curve = 9 * direction;
  const controlX = (startX + endX) / 2 - unitY * curve;
  const controlY = (startY + endY) / 2 + unitX * curve;
  return `M${startX},${startY}Q${controlX},${controlY} ${endX},${endY}`;
}

function clearProfilePath() {
  profilePathRequestToken += 1;
  pathLayer.selectAll("*").remove();
  if (nodeSelection) nodeSelection.classed("path-node", false);
  if (linkSelection) linkSelection.classed("path-edge", false);
  profilePathStatus.textContent = "";
  profilePathStatus.hidden = true;
  profilePathList.replaceChildren();
  profilePathList.hidden = true;
  profilePathButton.disabled = false;
}

function getProfileMarkerPosition(startBook) {
  const offset = 72;
  const margin = 24;
  let x = startBook.x - offset;
  let y = startBook.y - offset;
  if (x < margin) x = startBook.x + offset;
  if (y < margin) y = startBook.y + offset;
  return {
    x: Math.max(margin, Math.min(width - margin, x)),
    y: Math.max(margin, Math.min(height - margin, y)),
  };
}

function showProfilePath(path) {
  const pathIds = path.book_ids.map(String);
  const pathBookIds = new Set(pathIds);
  const segments = pathIds.slice(1).map((bookId, index) => ({
    source: bookById.get(pathIds[index]),
    target: bookById.get(bookId),
    coverage: path.coverages[index],
  }));
  pathLayer.selectAll("*").remove();
  pathLayer.selectAll("path")
    .data(segments)
    .join("path")
    .attr("class", "route-edge")
    .attr("d", edgePath)
    .attr("marker-end", "url(#coverage-arrow)")
    .append("title")
    .text(link =>
      `${link.source.title} → ${link.target.title} · couverture ${(link.coverage * 100).toFixed(1)} %`
    );

  const startBook = bookById.get(pathIds[0]);
  const profilePosition = getProfileMarkerPosition(startBook);
  const deltaX = startBook.x - profilePosition.x;
  const deltaY = startBook.y - profilePosition.y;
  const distance = Math.hypot(deltaX, deltaY);
  const endX = startBook.x - (deltaX / distance) * (nodeRadius(startBook) + 8);
  const endY = startBook.y - (deltaY / distance) * (nodeRadius(startBook) + 8);
  pathLayer.append("path")
    .attr("class", "route-edge profile-edge")
    .attr(
      "d",
      `M${profilePosition.x},${profilePosition.y}L${endX},${endY}`
    )
    .attr("marker-end", "url(#coverage-arrow)")
    .append("title")
    .text(`Votre vocabulaire → ${startBook.title} · couverture ${(path.profile_coverage * 100).toFixed(1)} %`);

  const profileMarker = pathLayer.append("g")
    .attr(
      "transform",
      `translate(${profilePosition.x},${profilePosition.y})`
    )
    .attr("class", "profile-marker");
  profileMarker.append("circle").attr("r", 16);
  profileMarker.append("text").attr("dy", "0.35em").text("P");
  profileMarker.append("title").text("Vocabulaire de l’utilisateur");

  nodeSelection.classed("path-node", book => pathBookIds.has(book.id));
}

function validateProfilePath(path, targetId, requireMetrics = false) {
  if (
    !path ||
    !Array.isArray(path.book_ids) ||
    path.book_ids.length === 0 ||
    !Array.isArray(path.coverages) ||
    path.coverages.length !== path.book_ids.length - 1 ||
    path.book_ids[path.book_ids.length - 1] !== targetId ||
    new Set(path.book_ids).size !== path.book_ids.length ||
    path.book_ids.some(bookId => !bookById.has(String(bookId))) ||
    !Number.isFinite(path.profile_coverage) ||
    path.profile_coverage <= 0 ||
    path.profile_coverage > 1 ||
    !Number.isFinite(path.minimum_coverage) ||
    path.minimum_coverage <= 0 ||
    path.minimum_coverage > 1 ||
    path.coverages.some(
      coverage => !Number.isFinite(coverage) || coverage <= 0 || coverage > 1
    ) ||
    (requireMetrics && (
      !Number.isSafeInteger(path.word_count) ||
      path.word_count < 0 ||
      path.transition_count !== path.book_ids.length
    )) ||
    (path.word_count !== undefined &&
      (!Number.isSafeInteger(path.word_count) || path.word_count < 0)) ||
    (path.transition_count !== undefined &&
      path.transition_count !== path.book_ids.length)
  ) {
    throw new Error("L’API a renvoyé un parcours directionnel invalide.");
  }
}

async function showProfilePaths() {
  const targetId = selectedBookId;
  if (targetId === null) return;

  clearProfilePath();
  const requestToken = ++profilePathRequestToken;
  profilePathButton.disabled = true;
  profilePathStatus.hidden = false;
  profilePathStatus.textContent = "Calcul des parcours depuis votre vocabulaire…";

  try {
    const result = await fetchJson(
      `/api/coverage-path/${encodeURIComponent(targetId)}?k=5&min_coverage=0.9`
    );
    if (requestToken !== profilePathRequestToken || selectedBookId !== targetId) {
      return;
    }
    if (!Array.isArray(result.paths)) {
      throw new Error("L’API a renvoyé une liste de parcours invalide.");
    }
    result.paths.forEach(path => validateProfilePath(path, targetId, true));
    if (result.paths.length === 0) {
      profilePathStatus.textContent =
        "Aucun parcours ne respecte le seuil de couverture de 90 %. La cible est peut-être déjà lue.";
      return;
    }

    profilePathList.replaceChildren(...result.paths.map((path, index) => {
      const item = document.createElement("li");
      const button = document.createElement("button");
      const title = document.createElement("strong");
      const details = document.createElement("span");
      button.type = "button";
      button.className = "path-option";
      button.setAttribute("aria-pressed", "false");
      const formattedWordCount = path.word_count.toLocaleString("fr-FR");
      const transitionCount = path.transition_count;
      title.textContent = [
        `Parcours ${index + 1}`,
        `${formattedWordCount} mot${path.word_count === 1 ? "" : "s"}`,
        `${transitionCount} transition${transitionCount === 1 ? "" : "s"}`,
      ].join(" · ");
      details.textContent = [
        `Départ : ${(path.profile_coverage * 100).toFixed(1)} %`,
        `minimum : ${(path.minimum_coverage * 100).toFixed(1)} %`,
        ...path.book_ids.map(bookId => bookById.get(String(bookId)).title),
      ].join(" · ");
      button.append(title, details);
      button.addEventListener("click", async () => {
        if (selectedBookId !== targetId) return;
        const options = [...profilePathList.querySelectorAll(".path-option")];
        options.forEach(option => { option.disabled = true; });
        profilePathStatus.textContent = "Enregistrement du chemin dans votre profil…";
        try {
          const savedPath = await fetchJson("/api/current-path", {
            method: "PUT",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ ...path, target_id: targetId }),
          });
          if (requestToken !== profilePathRequestToken || selectedBookId !== targetId) {
            return;
          }
          options.forEach(option =>
            option.setAttribute("aria-pressed", String(option === button))
          );
          showProfilePath(savedPath);
          profilePathStatus.textContent =
            `Parcours ${index + 1} enregistré comme chemin en cours · couverture minimale ${(path.minimum_coverage * 100).toFixed(1)} %.`;
        } catch (error) {
          console.error("Impossible d’enregistrer le parcours directionnel :", error);
          if (requestToken === profilePathRequestToken) {
            profilePathStatus.textContent =
              `Le parcours n’a pas pu être enregistré : ${error.message}`;
          }
        } finally {
          if (requestToken === profilePathRequestToken) {
            options.forEach(option => { option.disabled = false; });
          }
        }
      });
      item.append(button);
      return item;
    }));
    profilePathList.hidden = false;
    profilePathStatus.textContent =
      "Sélectionnez un parcours pour l’enregistrer comme chemin en cours.";
  } catch (error) {
    console.error("Impossible de calculer le parcours directionnel :", error);
    if (requestToken === profilePathRequestToken) {
      profilePathStatus.textContent = `Le parcours n’a pas pu être calculé : ${error.message}`;
    }
  } finally {
    if (requestToken === profilePathRequestToken) {
      profilePathButton.disabled = false;
    }
  }
}

async function restoreCurrentPathFromQuery() {
  const targetId = new URLSearchParams(window.location.search).get("target_id");
  if (!targetId) return;

  focusBook(targetId);
  profilePathStatus.hidden = false;
  profilePathStatus.textContent = "Chargement du chemin en cours…";
  try {
    const path = await fetchJson("/api/current-path");
    if (!path || String(path.target_id) !== targetId) {
      profilePathStatus.textContent =
        "Aucun chemin en cours n’est enregistré pour ce livre.";
      return;
    }
    validateProfilePath(path, targetId);
    showProfilePath(path);
    profilePathStatus.textContent =
      "Chemin en cours chargé depuis votre profil.";
  } catch (error) {
    console.error("Impossible de charger le chemin en cours :", error);
    profilePathStatus.textContent =
      `Le chemin en cours n’a pas pu être chargé : ${error.message}`;
  }
}

function drawGraph(graphLinks) {
  const links = graphLinks.map(link => ({
    source: String(link.source),
    target: String(link.target),
    coverage: Number(link.coverage),
  }));
  const adjacency = createAdjacency(books.map(book => book.id), links);
  outgoingById = adjacency.outgoing;
  incomingById = adjacency.incoming;

  const simulation = d3.forceSimulation(books)
    .randomSource(d3.randomLcg(0.42))
    .force(
      "link",
      d3.forceLink(links)
        .id(book => book.id)
        .distance(link => 55 + (1 - link.coverage) * 120)
        .strength(0.16)
    )
    .force("charge", d3.forceManyBody().strength(-22))
    .force("center", d3.forceCenter(width / 2, height / 2))
    .force("collision", d3.forceCollide(5).iterations(2))
    .stop();

  simulation.tick(300);

  linkSelection = linkLayer.selectAll("path")
    .data(links)
    .join("path")
    .attr("class", "link")
    .attr("d", edgePath)
    .attr("stroke", link => d3.interpolateViridis(link.coverage))
    .attr("stroke-width", link => 0.8 + link.coverage * 1.1)
    .attr("marker-end", "url(#coverage-arrow)");

  linkSelection.append("title")
    .text(link =>
      `${link.source.id} → ${link.target.id} · couverture ${(link.coverage * 100).toFixed(1)} %`
    );

  nodeSelection = nodeLayer.selectAll("g")
    .data(books, book => book.id)
    .join("g")
    .attr("class", "node")
    .attr("transform", book => `translate(${book.x},${book.y})`)
    .attr("tabindex", 0)
    .attr(
      "aria-label",
      book => `${book.title}, ${outgoingById.get(book.id).length} sorties`
    )
    .on("click", (event, book) => {
      event.stopPropagation();
      renderDetails(book.id);
    })
    .on("keydown", (event, book) => {
      if (event.key === "Enter" || event.key === " ") {
        event.preventDefault();
        renderDetails(book.id);
      }
    });

  nodeSelection.append("circle")
    .attr("r", nodeRadius)
    .attr("fill", book => d3.interpolateBlues(
      Math.min(1, (outgoingById.get(book.id).length + 1) / 6)
    ));
  nodeSelection.append("text")
    .attr("class", "node-label")
    .attr("dx", 10)
    .attr("dy", -8)
    .text(book => book.title);
  nodeSelection.append("title")
    .text(book => `${book.title} · ${outgoingById.get(book.id).length} sorties`);

  svg.on("click", event => {
    if (event.target === svg.node()) renderDetails(null);
  });
  updateSelection();
}

function hideSearchResults() {
  searchResults.hidden = true;
  searchInput.setAttribute("aria-expanded", "false");
}

function showSearchResults(query) {
  searchResults.replaceChildren();
  if (query.trim().length < 2) {
    hideSearchResults();
    return;
  }

  const normalizedQuery = query.trim().toLocaleLowerCase("fr");
  const matches = books.filter(book =>
    book.title.toLocaleLowerCase("fr").includes(normalizedQuery) ||
    book.id.includes(normalizedQuery)
  ).slice(0, 10);

  if (matches.length === 0) {
    const empty = document.createElement("div");
    empty.className = "search-result";
    empty.textContent = "Aucun livre trouvé";
    searchResults.append(empty);
  } else {
    for (const book of matches) {
      const button = document.createElement("button");
      const title = document.createElement("strong");
      const meta = document.createElement("span");
      button.type = "button";
      button.className = "search-result";
      button.setAttribute("role", "option");
      title.textContent = book.title;
      meta.textContent = `${book.author || "Auteur inconnu"} · ID ${book.id}`;
      button.append(title, meta);
      button.addEventListener("click", () => {
        searchInput.value = book.title;
        hideSearchResults();
        focusBook(book.id);
      });
      searchResults.append(button);
    }
  }

  searchResults.hidden = false;
  searchInput.setAttribute("aria-expanded", "true");
}

function focusBook(bookId) {
  const book = bookById.get(bookId);
  if (!book) return;
  renderDetails(bookId);
  const scale = 2.2;
  svg.transition().duration(350).call(
    zoom.transform,
    d3.zoomIdentity
      .translate(width / 2 - book.x * scale, height / 2 - book.y * scale)
      .scale(scale)
  );
}

async function loadGraph() {
  try {
    const [bookData, graphData] = await Promise.all([
      fetchJson("/api/books"),
      fetchJson("/api/coverage-graph"),
    ]);
    if (!Array.isArray(bookData.books) || !Array.isArray(graphData.links)) {
      throw new Error("L’API a renvoyé un format de graphe invalide.");
    }

    books = bookData.books
      .map(book => ({
        id: String(book.id),
        title: String(book.title),
        author: String(book.author ?? ""),
      }))
      .sort((a, b) => a.id.localeCompare(b.id));
    bookById = new Map(books.map(book => [book.id, book]));
    status.textContent =
      `${books.length.toLocaleString("fr-FR")} livres · ` +
      `${graphData.links.length.toLocaleString("fr-FR")} flèches · ` +
      `jusqu’à ${graphData.neighbor_limit ?? NEIGHBOR_LIMIT} sorties par livre`;
    drawGraph(graphData.links);
    await restoreCurrentPathFromQuery();
  } catch (error) {
    console.error("Impossible de charger le graphe directionnel :", error);
    status.textContent = "Le graphe n’a pas pu être chargé.";
    errorPanel.textContent = error.message;
    errorPanel.hidden = false;
  }
}

searchInput.addEventListener("input", () => showSearchResults(searchInput.value));
searchInput.addEventListener("keydown", event => {
  if (event.key === "Escape") hideSearchResults();
  if (event.key === "Enter") {
    const firstResult = searchResults.querySelector("button");
    if (firstResult) {
      event.preventDefault();
      firstResult.click();
    }
  }
});
document.addEventListener("click", event => {
  if (!event.target.closest(".search-area")) hideSearchResults();
});
document.querySelector("#reset-view").addEventListener("click", () => {
  renderDetails(null);
  searchInput.value = "";
  hideSearchResults();
  svg.transition().duration(350).call(zoom.transform, d3.zoomIdentity);
});
profilePathButton.addEventListener("click", showProfilePaths);

loadGraph();
