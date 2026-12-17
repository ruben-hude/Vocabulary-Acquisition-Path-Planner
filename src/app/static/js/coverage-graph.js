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
const selectedLinkLayer = viewport.append("g");
const pathLayer = viewport.append("g");
const nodeLayer = viewport.append("g");
const width = 1600;
const LEGACY_LAYOUT_HEIGHT = 1000;
const SIMILARITY_LAYOUT_HEIGHT = 1280;
let height = LEGACY_LAYOUT_HEIGHT;
const NEIGHBOR_LIMIT = 5;
const SIMILARITY_LAYOUT_MIN_DISTANCE = 68;
const SIMILARITY_LAYOUT_DISTANCE_RANGE = 210;
const SIMILARITY_LAYOUT_STRENGTH = 0.27;
const SIMILARITY_LAYOUT_REPULSION = -30;
let minCoverage = null;

const searchInput = document.querySelector("#book-search");
const searchResults = document.querySelector("#search-results");
const emptyDetails = document.querySelector("#empty-details");
const bookDetails = document.querySelector("#book-details");
const outgoingList = document.querySelector("#outgoing-list");
const incomingList = document.querySelector("#incoming-list");
const profilePathButton = document.querySelector("#profile-path-button");
const profilePathStatus = document.querySelector("#profile-path-status");
const profilePathList = document.querySelector("#profile-path-list");
const profilePathView = document.querySelector("#profile-path-view");
const profilePathBackButton = document.querySelector("#profile-path-back");
const profilePathSteps = document.querySelector("#profile-path-steps");
const selectProfilePathButton = document.querySelector("#select-profile-path");
const neighborDetails = document.querySelector("#neighbor-details");
const minimumCoverageLabel = document.querySelector("#minimum-coverage-label");
const layoutToggle = document.querySelector("#layout-toggle");

let books = [];
let bookById = new Map();
let outgoingById = new Map();
let incomingById = new Map();
let graphLinkKeys = new Set();
let selectedBookId = null;
let linkSelection = null;
let nodeSelection = null;
let profilePathRequestToken = 0;
let displayedProfilePath = null;
let layoutPositions = null;
let layoutMode = "similarity";

const zoom = d3.zoom()
  .scaleExtent([0.25, 8])
  .on("zoom", event => viewport.attr("transform", event.transform));

svg.call(zoom).on("dblclick.zoom", null);

function formatMinimumCoverage() {
  return `${(minCoverage * 100).toLocaleString("fr-FR", {
    maximumFractionDigits: 1,
  })} %`;
}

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

function linkKey(source, target) {
  const sourceId = typeof source === "object" ? source.id : source;
  const targetId = typeof target === "object" ? target.id : target;
  return `${sourceId}\u0000${targetId}`;
}

function renderSelectedIncomingLinks(incoming) {
  const links = incoming
    .filter(neighbor =>
      !graphLinkKeys.has(linkKey(neighbor.id, selectedBookId))
    )
    .map(neighbor => ({
      source: bookById.get(neighbor.id),
      target: bookById.get(selectedBookId),
      coverage: neighbor.coverage,
    }));

  const selection = selectedLinkLayer.selectAll("path")
    .data(links, link => linkKey(link.source.id, link.target.id))
    .join("path")
    .attr("class", "link active selected-incoming")
    .attr("d", edgePath)
    .attr("stroke", link => d3.interpolateViridis(link.coverage))
    .attr("stroke-width", link => 0.8 + link.coverage * 1.1)
    .attr("marker-end", "url(#coverage-arrow)");

  selection.selectAll("title")
    .data(link => [link])
    .join("title")
    .text(link =>
      `${link.source.id} → ${link.target.id} · couverture ${(link.coverage * 100).toFixed(1)} %`
    );
}

function updateSelection() {
  const outgoing = outgoingById.get(selectedBookId) ?? [];
  const incoming = incomingById.get(selectedBookId) ?? [];
  const outgoingIds = new Set(outgoing.map(neighbor => neighbor.id));
  const incomingIds = new Set(incoming.map(neighbor => neighbor.id));
  const activeLinkKeys = new Set([
    ...outgoing.map(neighbor => linkKey(selectedBookId, neighbor.id)),
    ...incoming.map(neighbor => linkKey(neighbor.id, selectedBookId)),
  ]);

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
      link => activeLinkKeys.has(linkKey(link.source, link.target))
    )
    .classed(
      "incoming-active",
      link => link.target.id === selectedBookId &&
        activeLinkKeys.has(linkKey(link.source, link.target))
    )
    .classed(
      "outgoing-active",
      link => link.source.id === selectedBookId &&
        activeLinkKeys.has(linkKey(link.source, link.target))
    )
    .classed(
      "dimmed",
      link => selectedBookId !== null &&
        !activeLinkKeys.has(linkKey(link.source, link.target))
    );
  renderSelectedIncomingLinks(incoming);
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
  displayedProfilePath = null;
  pathLayer.selectAll("*").remove();
  if (nodeSelection) nodeSelection.classed("path-node", false);
  if (linkSelection) linkSelection.classed("path-edge", false);
  profilePathStatus.textContent = "";
  profilePathStatus.hidden = true;
  profilePathList.replaceChildren();
  profilePathList.hidden = true;
  profilePathView.hidden = true;
  profilePathSteps.replaceChildren();
  neighborDetails.hidden = false;
  profilePathButton.hidden = false;
  profilePathButton.disabled = false;
  selectProfilePathButton.disabled = false;
  selectProfilePathButton.textContent = "Sélectionner ce parcours";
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

function profileEdgePath(startBook) {
  const profilePosition = getProfileMarkerPosition(startBook);
  const deltaX = startBook.x - profilePosition.x;
  const deltaY = startBook.y - profilePosition.y;
  const distance = Math.hypot(deltaX, deltaY);
  const endX = startBook.x - (deltaX / distance) * (nodeRadius(startBook) + 8);
  const endY = startBook.y - (deltaY / distance) * (nodeRadius(startBook) + 8);
  return `M${profilePosition.x},${profilePosition.y}L${endX},${endY}`;
}

function updatePathGeometry() {
  pathLayer.selectAll(".route-edge:not(.profile-edge)").attr("d", edgePath);
  pathLayer.select(".profile-edge").attr("d", profileEdgePath);
  pathLayer.select(".profile-marker").attr("transform", book => {
    const position = getProfileMarkerPosition(book);
    return `translate(${position.x},${position.y})`;
  });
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
  pathLayer.append("path")
    .datum(startBook)
    .attr("class", "route-edge profile-edge")
    .attr("d", profileEdgePath)
    .attr("marker-end", "url(#coverage-arrow)")
    .append("title")
    .text(`Votre vocabulaire → ${startBook.title} · couverture ${(path.profile_coverage * 100).toFixed(1)} %`);

  const profileMarker = pathLayer.append("g")
    .datum(startBook)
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

function showProfilePathDetails(path, index, { saved = false, restored = false } = {}) {
  displayedProfilePath = { path, index, saved };
  profilePathList.querySelectorAll(".path-option").forEach((option, optionIndex) => {
    option.setAttribute("aria-pressed", String(optionIndex === index));
  });
  showProfilePath(path);
  profilePathSteps.replaceChildren(...path.book_ids.map((bookId, stepIndex) => {
    const id = String(bookId);
    const book = bookById.get(id);
    const item = document.createElement("li");
    const button = document.createElement("button");
    const stepNumber = document.createElement("span");
    const copy = document.createElement("span");
    const title = document.createElement("strong");
    const coverage = document.createElement("span");
    const sourceTitle = stepIndex === 0
      ? "votre vocabulaire"
      : bookById.get(String(path.book_ids[stepIndex - 1])).title;

    button.type = "button";
    button.className = "path-step";
    button.setAttribute("aria-label", `Afficher les informations de ${book.title}`);
    stepNumber.className = "path-step-index";
    stepNumber.textContent = String(stepIndex + 1);
    copy.className = "path-step-copy";
    title.textContent = book.title;
    coverage.textContent = `Couverture depuis ${sourceTitle} : ${
      ((stepIndex === 0 ? path.profile_coverage : path.coverages[stepIndex - 1]) * 100).toFixed(1)
    } %`;
    copy.append(title, coverage);
    button.append(stepNumber, copy);
    window.BookModal.attach(button, id);
    item.append(button);
    return item;
  }));

  profilePathList.hidden = true;
  profilePathView.hidden = false;
  profilePathBackButton.hidden = restored;
  profilePathButton.hidden = true;
  neighborDetails.hidden = true;
  selectProfilePathButton.disabled = saved;
  selectProfilePathButton.textContent = saved
    ? "Parcours sélectionné"
    : "Sélectionner ce parcours";
  profilePathStatus.hidden = false;
  profilePathStatus.textContent = saved
    ? "Ce parcours est sélectionné pour être affiché sur la page Profil."
    : `Parcours ${index + 1} affiché. Sa sélection pour le profil reste manuelle.`;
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
      `/api/coverage-path/${encodeURIComponent(targetId)}?k=5&min_coverage=${encodeURIComponent(minCoverage)}`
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
        `Aucun parcours ne respecte le seuil de couverture de ${formatMinimumCoverage()}. La cible est peut-être déjà lue.`;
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
      button.addEventListener("click", () => {
        if (selectedBookId !== targetId) return;
        showProfilePathDetails(path, index);
      });
      item.append(button);
      return item;
    }));
    profilePathList.hidden = false;
    profilePathStatus.textContent =
      "Sélectionnez un parcours pour afficher ses étapes.";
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

async function selectDisplayedProfilePath() {
  const selection = displayedProfilePath;
  if (!selection || selection.saved || selectedBookId === null) return;

  const requestToken = profilePathRequestToken;
  selectProfilePathButton.disabled = true;
  profilePathStatus.hidden = false;
  profilePathStatus.textContent = "Enregistrement du parcours pour la page Profil…";
  try {
    const savedPath = await fetchJson("/api/current-path", {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        ...selection.path,
        target_id: selectedBookId,
      }),
    });
    if (
      requestToken !== profilePathRequestToken ||
      displayedProfilePath !== selection ||
      selectedBookId !== String(savedPath.target_id)
    ) {
      return;
    }

    selection.path = savedPath;
    selection.saved = true;
    showProfilePath(savedPath);
    selectProfilePathButton.textContent = "Parcours sélectionné";
    profilePathStatus.textContent =
      "Parcours sélectionné : il sera affiché sur la page Profil.";
  } catch (error) {
    console.error("Impossible d’enregistrer le parcours directionnel :", error);
    if (requestToken === profilePathRequestToken) {
      profilePathStatus.textContent =
        `Le parcours n’a pas pu être sélectionné : ${error.message}`;
    }
  } finally {
    if (requestToken === profilePathRequestToken && displayedProfilePath === selection) {
      selectProfilePathButton.disabled = selection.saved;
    }
  }
}

function returnToProfilePathList() {
  if (!displayedProfilePath || displayedProfilePath.index === null) return;
  profilePathView.hidden = true;
  profilePathList.hidden = false;
  profilePathStatus.hidden = false;
  profilePathStatus.textContent = "Sélectionnez un parcours pour afficher ses étapes.";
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
    showProfilePathDetails(path, null, { saved: true, restored: true });
  } catch (error) {
    console.error("Impossible de charger le chemin en cours :", error);
    profilePathStatus.textContent =
      `Le chemin en cours n’a pas pu être chargé : ${error.message}`;
  }
}

function calculateLayoutPositions(
  links,
  distance,
  strength,
  layoutHeight,
  repulsion,
) {
  const nodes = books.map(book => ({ id: book.id }));
  const forceLinks = links.map(link => ({
    ...link,
    source: String(link.source),
    target: String(link.target),
  }));
  const simulation = d3.forceSimulation(nodes)
    .randomSource(d3.randomLcg(0.42))
    .force(
      "link",
      d3.forceLink(forceLinks)
        .id(book => book.id)
        .distance(distance)
        .strength(strength)
    )
    .force("charge", d3.forceManyBody().strength(repulsion))
    .force("center", d3.forceCenter(width / 2, layoutHeight / 2))
    .force("collision", d3.forceCollide(5).iterations(2))
    .stop();

  simulation.tick(300);
  return new Map(nodes.map(book => [
    book.id,
    { x: book.x, y: book.y },
  ]));
}

function setBookPositions(mode) {
  const positions = layoutPositions[mode];
  for (const book of books) {
    const position = positions.get(book.id);
    book.x = position.x;
    book.y = position.y;
  }
}

function updateLayoutToggle() {
  const similarityMode = layoutMode === "similarity";
  layoutToggle.setAttribute("aria-pressed", String(similarityMode));
  layoutToggle.textContent = similarityMode
    ? "Disposition : similarité"
    : "Disposition : ancienne";
  layoutToggle.title = similarityMode
    ? "Cliquez pour revenir à la disposition précédente."
    : "Cliquez pour activer la disposition par similarité.";
}

function applyLayout(mode) {
  layoutMode = mode;
  height = mode === "similarity"
    ? SIMILARITY_LAYOUT_HEIGHT
    : LEGACY_LAYOUT_HEIGHT;
  svg.attr("viewBox", `0 0 ${width} ${height}`);
  setBookPositions(mode);
  nodeSelection.attr("transform", book => `translate(${book.x},${book.y})`);
  linkSelection.attr("d", edgePath);
  selectedLinkLayer.selectAll("path").attr("d", edgePath);
  updatePathGeometry();
  updateSelection();
  updateLayoutToggle();

  if (selectedBookId !== null) {
    const book = bookById.get(selectedBookId);
    const scale = d3.zoomTransform(svg.node()).k;
    svg.transition().duration(350).call(
      zoom.transform,
      d3.zoomIdentity
        .translate(width / 2 - book.x * scale, height / 2 - book.y * scale)
        .scale(scale)
    );
  }
}

function drawGraph(graphLinks, incomingLinks, layoutLinks) {
  const links = graphLinks.map(link => ({
    source: String(link.source),
    target: String(link.target),
    coverage: Number(link.coverage),
  }));
  const adjacency = createAdjacency(books.map(book => book.id), links);
  const incomingAdjacency = createAdjacency(
    books.map(book => book.id),
    incomingLinks.map(link => ({
      source: String(link.source),
      target: String(link.target),
      coverage: Number(link.coverage),
    })),
  );
  const similarityLinks = layoutLinks.map(link => ({
    source: String(link.source),
    target: String(link.target),
    similarity: Number(link.similarity),
  }));
  if (similarityLinks.some(link =>
    !bookById.has(link.source) ||
    !bookById.has(link.target) ||
    link.source === link.target ||
    !Number.isFinite(link.similarity) ||
    link.similarity <= 0 ||
    link.similarity > 1
  )) {
    throw new Error("Le graphe contient un lien de disposition invalide.");
  }
  outgoingById = adjacency.outgoing;
  incomingById = incomingAdjacency.incoming;
  graphLinkKeys = new Set(
    links.map(link => linkKey(link.source, link.target))
  );

  layoutPositions = {
    legacy: calculateLayoutPositions(
      links,
      link => 55 + (1 - link.coverage) * 120,
      () => 0.16,
      LEGACY_LAYOUT_HEIGHT,
      -22,
    ),
    similarity: calculateLayoutPositions(
      similarityLinks,
      link => SIMILARITY_LAYOUT_MIN_DISTANCE
        + (1 - link.similarity) * SIMILARITY_LAYOUT_DISTANCE_RANGE,
      link => SIMILARITY_LAYOUT_STRENGTH
        * link.similarity
        * link.similarity,
      SIMILARITY_LAYOUT_HEIGHT,
      SIMILARITY_LAYOUT_REPULSION,
    ),
  };
  layoutMode = "similarity";
  height = SIMILARITY_LAYOUT_HEIGHT;
  svg.attr("viewBox", `0 0 ${width} ${height}`);
  setBookPositions(layoutMode);
  const renderedLinks = links.map(link => ({
    ...link,
    source: bookById.get(link.source),
    target: bookById.get(link.target),
  }));

  linkSelection = linkLayer.selectAll("path")
    .data(renderedLinks)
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
  layoutToggle.disabled = false;
  updateLayoutToggle();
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
    if (
      !Array.isArray(bookData.books) ||
      !Array.isArray(graphData.links) ||
      !Array.isArray(graphData.incoming_links) ||
      !Array.isArray(graphData.layout_links) ||
      !Number.isFinite(graphData.min_coverage) ||
      graphData.min_coverage < 0 ||
      graphData.min_coverage > 1
    ) {
      throw new Error("L’API a renvoyé un format de graphe invalide.");
    }

    minCoverage = graphData.min_coverage;
    minimumCoverageLabel.textContent = formatMinimumCoverage();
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
    drawGraph(
      graphData.links,
      graphData.incoming_links,
      graphData.layout_links,
    );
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
layoutToggle.addEventListener("click", () => {
  applyLayout(layoutMode === "similarity" ? "legacy" : "similarity");
});
profilePathButton.addEventListener("click", showProfilePaths);
selectProfilePathButton.addEventListener("click", selectDisplayedProfilePath);
profilePathBackButton.addEventListener("click", returnToProfilePathList);

loadGraph();
