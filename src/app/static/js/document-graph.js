const status = document.querySelector("#graph-status");
const errorPanel = document.querySelector("#graph-error");
if (!window.d3) {
  const message = "La bibliothèque D3.js n’a pas pu être chargée.";
  status.textContent = "Le graphe n’a pas pu être chargé.";
  errorPanel.textContent = message;
  errorPanel.hidden = false;
  throw new Error(message);
}

const svg = d3.select("#book-graph");
const viewport = svg.append("g").attr("class", "viewport");
const linkLayer = viewport.append("g");
const nodeLayer = viewport.append("g");
const profileLayer = viewport.append("g");
const width = 1600;
const height = 1000;
const PATH_INDEX_FONT_SIZE = 42;
const PATH_INDEX_STROKE_WIDTH = 7.5;
const PROFILE_MARKER_RADIUS = 34.1;

const searchInput = document.querySelector("#book-search");
const searchResults = document.querySelector("#search-results");
const emptyDetails = document.querySelector("#empty-details");
const bookDetails = document.querySelector("#book-details");
const readerPathButton = document.querySelector("#reader-path-button");
const readerPathStatus = document.querySelector("#reader-path-status");
const readerPathList = document.querySelector("#reader-path-list");

let books = [];
let bookById = new Map();
let adjacency = new Map();
let selectedBookId = null;
let activePathIds = null;
let linkSelection = null;
let nodeSelection = null;
let profileMarker = null;
let profileMarkerPosition = null;
let currentZoomScale = 1;

const zoom = d3.zoom()
  .scaleExtent([0.25, 8])
  .on("zoom", event => {
    viewport.attr("transform", event.transform);
    currentZoomScale = event.transform.k;
    const inverseScale = 1 / event.transform.k;
    nodeLayer.selectAll(".path-index")
      .style("font-size", `${PATH_INDEX_FONT_SIZE * inverseScale}px`)
      .style("stroke-width", `${PATH_INDEX_STROKE_WIDTH * inverseScale}px`);
    if (profileMarker && profileMarkerPosition) {
      profileMarker.attr(
        "transform",
        `translate(${profileMarkerPosition.x},${profileMarkerPosition.y}) ` +
          `scale(${inverseScale})`
      );
    }
  });

svg.call(zoom).on("dblclick.zoom", null);

async function fetchJson(path) {
  const response = await fetch(path);
  const payload = await response.json();
  if (!response.ok) {
    throw new Error(payload.detail || `Request failed (${response.status})`);
  }
  return payload;
}

function nodeRadius(book) {
  const degree = adjacency.get(book.id)?.length ?? 0;
  return Math.min(8, 2.5 + Math.sqrt(degree) * 0.45);
}

function edgeKey(sourceId, targetId) {
  return [sourceId, targetId].sort().join("\u0000");
}

function createAdjacency(bookIds, links) {
  const result = new Map(bookIds.map(id => [id, []]));
  for (const link of links) {
    const source = String(link.source);
    const target = String(link.target);
    const similarity = Number(link.similarity);
    if (
      !result.has(source) ||
      !result.has(target) ||
      source === target ||
      !Number.isFinite(similarity) ||
      similarity <= 0 ||
      similarity > 1
    ) {
      throw new Error("The document graph contains an invalid edge.");
    }
    result.get(source).push({ id: target, similarity });
    result.get(target).push({ id: source, similarity });
  }
  for (const neighbors of result.values()) {
    neighbors.sort((a, b) => b.similarity - a.similarity || a.id.localeCompare(b.id));
  }
  return result;
}

function updateSelection() {
  const pathNodeIds = new Set(activePathIds ?? []);
  const pathEdgeKeys = new Set(
    (activePathIds ?? []).slice(1).map((bookId, index) =>
      edgeKey(activePathIds[index], bookId)
    )
  );
  const neighborIds = new Set(
    (adjacency.get(selectedBookId) ?? []).map(neighbor => neighbor.id)
  );
  nodeSelection
    .classed("selected", book => book.id === selectedBookId)
    .classed("path-node", book => pathNodeIds.has(book.id))
    .classed(
      "neighbor",
      book => activePathIds === null && neighborIds.has(book.id)
    )
    .classed(
      "dimmed",
      book => activePathIds !== null
        ? !pathNodeIds.has(book.id)
        : selectedBookId !== null &&
          book.id !== selectedBookId &&
          !neighborIds.has(book.id)
    );

  linkSelection
    .classed("path-edge", link =>
      pathEdgeKeys.has(edgeKey(link.source.id, link.target.id))
    )
    .classed("active", link =>
      activePathIds === null &&
      selectedBookId !== null &&
      (link.source.id === selectedBookId || link.target.id === selectedBookId)
    )
    .classed(
      "dimmed",
      link => activePathIds !== null
        ? !pathEdgeKeys.has(edgeKey(link.source.id, link.target.id))
        : selectedBookId !== null &&
          link.source.id !== selectedBookId &&
          link.target.id !== selectedBookId
    );
}

function clearReaderPath() {
  activePathIds = null;
  profileLayer.selectAll("*").remove();
  profileMarker = null;
  profileMarkerPosition = null;
  if (nodeSelection) nodeSelection.select(".path-index").text("");
  readerPathStatus.textContent = "";
  readerPathStatus.hidden = true;
  readerPathList.replaceChildren();
  readerPathList.hidden = true;
  if (nodeSelection) updateSelection();
}

function renderDetails(bookId) {
  if (bookId !== selectedBookId) clearReaderPath();
  selectedBookId = bookId;
  if (bookId === null) {
    emptyDetails.hidden = false;
    bookDetails.hidden = true;
    updateSelection();
    return;
  }

  const book = bookById.get(bookId);
  const neighbors = adjacency.get(bookId) ?? [];
  const titleElement = document.querySelector("#book-title");
  titleElement.textContent = book.title;
  if (window.BookModal) window.BookModal.attach(titleElement, book.id);
  document.querySelector("#book-author").textContent = book.author || "Auteur inconnu";
  document.querySelector("#book-id").textContent = `Identifiant : ${book.id}`;
  document.querySelector("#neighbor-count").textContent =
    `${neighbors.length} voisin${neighbors.length === 1 ? "" : "s"} direct${neighbors.length === 1 ? "" : "s"}`;

  const list = document.querySelector("#neighbor-list");
  list.replaceChildren();
  for (const neighbor of neighbors.slice(0, 12)) {
    const neighborBook = bookById.get(neighbor.id);
    const item = document.createElement("li");
    const button = document.createElement("button");
    const title = document.createElement("strong");
    const score = document.createElement("span");
    title.textContent = neighborBook.title;
    score.textContent = `Jaccard ${(neighbor.similarity * 100).toFixed(1)}% · ID ${neighbor.id}`;
    button.append(title, score);
    button.addEventListener("click", () => focusBook(neighbor.id));
    item.className = "book-info-row";
    item.append(button);
    if (window.BookModal) item.append(window.BookModal.infoButton(neighbor.id, neighborBook.title));
    list.append(item);
  }

  emptyDetails.hidden = true;
  bookDetails.hidden = false;
  updateSelection();
}

function distanceToSegment(point, start, end) {
  const deltaX = end.x - start.x;
  const deltaY = end.y - start.y;
  const lengthSquared = deltaX * deltaX + deltaY * deltaY;
  const projection = lengthSquared === 0
    ? 0
    : Math.max(
      0,
      Math.min(
        1,
        ((point.x - start.x) * deltaX + (point.y - start.y) * deltaY) /
          lengthSquared
      )
    );
  return Math.hypot(
    point.x - (start.x + projection * deltaX),
    point.y - (start.y + projection * deltaY)
  );
}

function getProfileMarkerPosition(startBook) {
  const offset = 84;
  const diagonal = offset / Math.sqrt(2);
  const candidates = [
    { x: startBook.x - offset, y: startBook.y },
    { x: startBook.x + offset, y: startBook.y },
    { x: startBook.x, y: startBook.y - offset },
    { x: startBook.x, y: startBook.y + offset },
    { x: startBook.x - diagonal, y: startBook.y - diagonal },
    { x: startBook.x + diagonal, y: startBook.y - diagonal },
    { x: startBook.x - diagonal, y: startBook.y + diagonal },
    { x: startBook.x + diagonal, y: startBook.y + diagonal },
  ];
  const margin = 24;
  const inBounds = candidates.filter(position =>
    position.x >= margin &&
    position.x <= width - margin &&
    position.y >= margin &&
    position.y <= height - margin
  );
  const availablePositions = inBounds.length > 0
    ? inBounds
    : candidates.map(position => ({
      x: Math.max(margin, Math.min(width - margin, position.x)),
      y: Math.max(margin, Math.min(height - margin, position.y)),
    }));
  const otherBooks = books.filter(book => book.id !== startBook.id);
  let bestPosition = availablePositions[0];
  let bestClearance = -Infinity;

  for (const position of availablePositions) {
    const nodeClearance = Math.min(
      Infinity,
      ...otherBooks.map(book => Math.hypot(book.x - position.x, book.y - position.y))
    );
    const edgeClearance = Math.min(
      Infinity,
      ...otherBooks.map(book => distanceToSegment(book, startBook, position))
    );
    const boundaryClearance = Math.min(
      position.x,
      width - position.x,
      position.y,
      height - position.y
    );
    const clearance = Math.min(nodeClearance, edgeClearance, boundaryClearance);
    if (clearance > bestClearance) {
      bestPosition = position;
      bestClearance = clearance;
    }
  }

  return bestPosition;
}

function showPathOnGraph(pathIds) {
  activePathIds = pathIds;
  profileLayer.selectAll("*").remove();

  const startBook = bookById.get(pathIds[0]);
  profileMarkerPosition = getProfileMarkerPosition(startBook);
  profileLayer.append("line")
    .attr("class", "profile-edge")
    .attr("x1", profileMarkerPosition.x)
    .attr("y1", profileMarkerPosition.y)
    .attr("x2", startBook.x)
    .attr("y2", startBook.y);
  profileMarker = profileLayer.append("g")
    .attr("class", "profile-marker")
    .attr(
      "transform",
      `translate(${profileMarkerPosition.x},${profileMarkerPosition.y}) ` +
        `scale(${1 / currentZoomScale})`
    );
  profileMarker.append("circle").attr("r", PROFILE_MARKER_RADIUS);
  profileMarker.append("text")
    .attr("dy", "0.35em")
    .text("P");
  profileMarker.append("title")
    .text("Vocabulaire du lecteur — départ du parcours");

  const pathOrder = new Map(pathIds.map((bookId, index) => [bookId, index + 1]));
  nodeSelection.select(".path-index")
    .text(book => pathOrder.get(book.id) ?? "");
  readerPathList.replaceChildren();
  pathIds.forEach((bookId, index) => {
    const item = document.createElement("li");
    item.textContent = `${index + 1}. ${bookById.get(bookId).title}`;
    if (window.BookModal) window.BookModal.attach(item, bookId);
    if (index === pathIds.length - 1) item.classList.add("path-target");
    readerPathList.append(item);
  });
  readerPathList.hidden = false;
  updateSelection();

  const pathBooks = pathIds.map(bookId => bookById.get(bookId));
  const points = [...pathBooks, profileMarkerPosition];
  const minX = Math.min(...points.map(point => point.x));
  const maxX = Math.max(...points.map(point => point.x));
  const minY = Math.min(...points.map(point => point.y));
  const maxY = Math.max(...points.map(point => point.y));
  const padding = 140;
  const scale = Math.max(
    0.25,
    Math.min(
      8,
      (width - padding * 2) / Math.max(maxX - minX, 1),
      (height - padding * 2) / Math.max(maxY - minY, 1)
    )
  );
  const centerX = (minX + maxX) / 2;
  const centerY = (minY + maxY) / 2;
  svg.transition().duration(500).call(
    zoom.transform,
    d3.zoomIdentity
      .translate(width / 2 - centerX * scale, height / 2 - centerY * scale)
      .scale(scale)
  );
}

async function showReaderPath() {
  if (selectedBookId === null) return;

  const targetId = selectedBookId;
  clearReaderPath();
  readerPathButton.disabled = true;
  readerPathStatus.hidden = false;
  readerPathStatus.textContent = "Calcul du plus court chemin avec BFS…";
  readerPathList.replaceChildren();
  readerPathList.hidden = true;

  try {
    const path = await fetchJson(
      `/api/document-path/${encodeURIComponent(targetId)}`
    );
    if (!Array.isArray(path)) {
      throw new Error("L’API a renvoyé un chemin invalide.");
    }
    if (selectedBookId !== targetId) return;

    const pathIds = path.map(item => String(item.id));
    if (pathIds.length === 0) {
      activePathIds = null;
      profileLayer.selectAll("*").remove();
      readerPathStatus.textContent =
        "Aucun chemin trouvé avec le seuil de couverture actuel du profil (80 %). La cible est peut-être déjà lue ou aucun livre admissible ne permet de l’atteindre.";
      updateSelection();
      return;
    }
    if (
      pathIds[pathIds.length - 1] !== targetId ||
      pathIds.some(bookId => !bookById.has(bookId))
    ) {
      throw new Error("Le chemin renvoyé contient un livre inattendu.");
    }
    for (let index = 1; index < pathIds.length; index += 1) {
      const previousId = pathIds[index - 1];
      const currentId = pathIds[index];
      if (!adjacency.get(previousId)?.some(neighbor => neighbor.id === currentId)) {
        throw new Error("Le chemin renvoyé contient une arête absente du graphe.");
      }
    }

    readerPathStatus.textContent =
      `Chemin BFS trouvé : ${pathIds.length} livre${pathIds.length === 1 ? "" : "s"} à parcourir.`;
    showPathOnGraph(pathIds);
  } catch (error) {
    console.error("Impossible de calculer le chemin du lecteur :", error);
    if (selectedBookId === targetId) {
      activePathIds = null;
      profileLayer.selectAll("*").remove();
      readerPathStatus.textContent =
        `Le chemin n’a pas pu être calculé : ${error.message}`;
      updateSelection();
    }
  } finally {
    readerPathButton.disabled = false;
  }
}

function focusBook(bookId) {
  const book = bookById.get(bookId);
  if (!book) return;
  renderDetails(bookId);
  const scale = 2.2;
  const transform = d3.zoomIdentity
    .translate(width / 2 - book.x * scale, height / 2 - book.y * scale)
    .scale(scale);
  svg.transition().duration(350).call(zoom.transform, transform);
}

function drawGraph(graphLinks) {
  const links = graphLinks.map(link => ({
    source: String(link.source),
    target: String(link.target),
    similarity: Number(link.similarity),
  }));
  adjacency = createAdjacency(books.map(book => book.id), links);

  const simulation = d3.forceSimulation(books)
    .randomSource(d3.randomLcg(0.42))
    .force(
      "link",
      d3.forceLink(links)
        .id(book => book.id)
        .distance(link => 55 + (1 - link.similarity) * 120)
        .strength(0.16)
    )
    .force("charge", d3.forceManyBody().strength(-22))
    .force("center", d3.forceCenter(width / 2, height / 2))
    .force("collision", d3.forceCollide(5).iterations(2))
    .stop();

  simulation.tick(300);

  linkSelection = linkLayer.selectAll("line")
    .data(links)
    .join("line")
    .attr("class", "link")
    .attr("x1", link => link.source.x)
    .attr("y1", link => link.source.y)
    .attr("x2", link => link.target.x)
    .attr("y2", link => link.target.y)
    .attr("stroke", link => d3.interpolateViridis(link.similarity))
    .attr("stroke-width", link => 0.5 + link.similarity * 1.1);

  nodeSelection = nodeLayer.selectAll("g")
    .data(books, book => book.id)
    .join("g")
    .attr("class", "node")
    .attr("transform", book => `translate(${book.x},${book.y})`)
    .attr("tabindex", 0)
    .attr("role", "button")
    .attr("aria-label", book => `${book.title}, ${adjacency.get(book.id).length} voisins`)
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
      Math.min(1, (adjacency.get(book.id).length + 1) / 18)
    ));
  nodeSelection.append("text")
    .attr("class", "node-label")
    .attr("dx", 10)
    .attr("dy", -8)
    .text(book => book.title)
    .each(function (book) {
      // Clic sur le titre : fenêtre de description du livre
      if (window.BookModal) window.BookModal.attach(this, book.id);
    });
  nodeSelection.append("text")
    .attr("class", "path-index")
    .attr("dy", "0.35em");
  nodeSelection.append("title")
    .text(book => `${book.title} · ${adjacency.get(book.id).length} voisins`);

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
      const row = document.createElement("div");
      row.className = "book-info-row";
      row.append(button);
      if (window.BookModal) row.append(window.BookModal.infoButton(book.id, book.title));
      searchResults.append(row);
    }
  }

  searchResults.hidden = false;
  searchInput.setAttribute("aria-expanded", "true");
}

async function loadGraph() {
  try {
    const [bookData, graphData] = await Promise.all([
      fetchJson("/api/books"),
      fetchJson("/api/document-graph"),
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
      `${graphData.links.length.toLocaleString("fr-FR")} arêtes · ` +
      `top ${graphData.neighbor_limit} symétrisé`;

    drawGraph(graphData.links);
  } catch (error) {
    console.error("Impossible de charger le graphe Jaccard :", error);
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
readerPathButton.addEventListener("click", showReaderPath);

loadGraph();
