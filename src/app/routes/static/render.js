const graphElement = document.querySelector("#graph");
const canvas = document.querySelector("#link-canvas");
const context = canvas.getContext("2d");
const svg = d3.select("svg");
let width = graphElement.clientWidth;
let height = graphElement.clientHeight;

const nodeLayer = svg.append("g");
const MAX_SIMULATION_LINKS = 5000;

let books = [];
let allLinks = [];
let nodes = [];
let nodeSel = null;
let selectedNodeId = null;
let readBookIds = new Set();
let directLinks = [];
let pathLinks = [];
let currentLinks = [];
let nodeById = new Map();
let directLinksLoaded = false;
let lastLinkDraw = 0;
let viewMode = "book";
let bookViewSourceId = null;

const simulation = d3.forceSimulation(nodes)
  .force("link", d3.forceLink().id(d => d.id).distance(d => 40 + d.threshold * 1.5))
  .force("charge", d3.forceManyBody().strength(-30))
  .force("center", d3.forceCenter(width / 2, height / 2))
  .on("tick", ticked);

function resizeCanvas() {
  const pixelRatio = window.devicePixelRatio || 1;
  canvas.width = Math.max(1, Math.round(width * pixelRatio));
  canvas.height = Math.max(1, Math.round(height * pixelRatio));
  context.setTransform(pixelRatio, 0, 0, pixelRatio, 0, 0);
}

resizeCanvas();

function getBookId(name) {
  const match = /^book_(\d+)$/.exec(name);
  return match ? Number(match[1]) : null;
}

async function apiFetch(path) {
  const localHost = ["127.0.0.1", "localhost"].includes(window.location.hostname);
  const bases = localHost ? [""] : ["http://127.0.0.1:8000"];

  for (const base of bases) {
    try {
      const response = await fetch(`${base}${path}`);
      return response;
    } catch (error) {
      continue;
    }
  }

  throw new Error(`Unable to reach the API at ${path}`);
}

async function loadGraph() {
  try {
    const booksResponse = await apiFetch("/api/books");
    const booksData = await booksResponse.json();
    books = booksData.books
      .map(book => {
        const id = getBookId(book.name);
        return id === null ? null : {
          id: String(id),
          title: book.name,
        };
      })
      .filter(book => book !== null);

    const similaritiesResponse = await apiFetch("/api/similarities");
    const similaritiesData = await similaritiesResponse.json();
    allLinks = similaritiesData.links.map(link => ({
      source: String(link.source),
      target: String(link.target),
      threshold: link.similar_percent * 100,
      similarity: link.similar_percent,
    }));
    allLinks.sort((left, right) => right.threshold - left.threshold);

    const readBooksResponse = await apiFetch("/api/read-books");
    const readBooksData = await readBooksResponse.json();
    readBookIds = new Set(
      readBooksData.map(book => String(book.id))
    );

    nodes = [
      { id: "you", title: "you", kind: "user" },
      ...books.map(book => ({
        ...book,
        kind: readBookIds.has(book.id) ? "read" : "book",
      })),
    ];

    update(+d3.select("#seuil").property("value"));
  } catch (error) {
    console.error("Unable to load the graph:", error);
  }
}

function getLinksAboveThreshold(threshold) {
  let low = 0;
  let high = allLinks.length;
  while (low < high) {
    const middle = Math.floor((low + high) / 2);
    if (allLinks[middle].threshold >= threshold) {
      low = middle + 1;
    } else {
      high = middle;
    }
  }
  return allLinks.slice(0, low);
}

async function loadDirectLinks() {
  if (directLinksLoaded) {
    return;
  }
  directLinksLoaded = true;
  directLinks = [];

  if (readBookIds.size === 0) {
    return;
  }

  for (const readBookId of readBookIds) {
    directLinks.push({
      source: "you",
      target: readBookId,
      threshold: 100,
      similarity: 1,
    });

    for (const book of books) {
      if (readBookId === book.id) {
        continue;
      }

      try {
        const response = await apiFetch(
          `/api/similarity/${readBookId}/${book.id}`
        );
        const data = await response.json();
        const similarity = data.similar_percent;
        const threshold = similarity * 100;
        directLinks.push({
          source: "you",
          target: book.id,
          threshold,
          similarity,
        });
      } catch (error) {
        console.error(
          `Unable to calculate direct similarity for ${readBookId} -> ${book.id}:`,
          error
        );
      }
    }
  }

  const strongestLinks = new Map();
  for (const link of directLinks) {
    const current = strongestLinks.get(link.target);
    if (!current || link.similarity > current.similarity) {
      strongestLinks.set(link.target, link);
    }
  }
  directLinks = [...strongestLinks.values()];
}

async function showShortestPath(bookId) {
  if (readBookIds.has(bookId)) {
    pathLinks = [{
      source: "you",
      target: bookId,
      threshold: 100,
      similarity: 1,
      path: true,
    }];
    update(+d3.select("#seuil").property("value"));
    return;
  }

  try {
    const threshold = +d3.select("#seuil").property("value");
    const comprehensionThreshold = Number(
      Math.min(1, Math.max(0, threshold / 100)).toFixed(4)
    );
    if (!Number.isFinite(comprehensionThreshold)) {
      throw new Error("Invalid comprehension threshold");
    }

    const params = new URLSearchParams({
      comprehension_threshold: String(comprehensionThreshold),
    });
    const response = await apiFetch(
      `/api/path/${encodeURIComponent(bookId)}?${params.toString()}`
    );
    const path = await response.json();
    if (!response.ok) {
      throw new Error(path.detail || "Unable to calculate the path");
    }
    if (!Array.isArray(path)) {
      throw new Error("The path API returned an invalid response");
    }

    pathLinks = [];
    let previousId = "you";
    for (const step of path) {
      const stepId = String(step.id);
      if (stepId === previousId) {
        continue;
      }
      pathLinks.push({
        source: previousId,
        target: stepId,
        threshold: 100,
        similarity: 1,
        path: true,
      });
      previousId = stepId;
    }
  } catch (error) {
    console.error(`Unable to calculate the path to ${bookId}:`, error);
    pathLinks = [];
  }

  update(+d3.select("#seuil").property("value"));
}

function update(threshold) {
  let links;

  if (viewMode === "book") {
    links = getLinksAboveThreshold(threshold);
    if (bookViewSourceId !== null) {
      links = links.filter(link =>
        link.source === bookViewSourceId ||
        link.target === bookViewSourceId
      );
    }
  } else if (selectedNodeId === null) {
    links = directLinks
      .filter(link => link.threshold >= threshold)
      .map(link => ({ ...link }));
  } else {
    links = pathLinks.map(link => ({ ...link }));
  }

  const visibleNodes = viewMode === "book"
    ? nodes.filter(node => node.kind !== "user")
    : nodes;
  currentLinks = links;
  nodeById = new Map(visibleNodes.map(node => [node.id, node]));
  simulation.nodes(visibleNodes);

  const layoutLinks = links.slice(0, MAX_SIMULATION_LINKS);
  simulation.force("link").links(
    layoutLinks.map(link => ({ ...link }))
  );

  nodeSel = nodeLayer.selectAll("g")
    .data(visibleNodes, d => d.id)
    .join(enter => {
      const g = enter.append("g").call(drag(simulation));
      g.append("circle").attr("r", d =>
        d.kind === "user" ? 18 : d.kind === "read" ? 16 : 14
      ).attr("fill", d =>
        d.kind === "user"
          ? "#6a3d9a"
          : d.kind === "read"
            ? "#2c7fb8"
            : "steelblue"
      );
      g.append("text").attr("dy", 28).attr("text-anchor", "middle").text(d => d.title);
      return g;
    });

  d3.select("#link-count").text(links.length.toLocaleString());
  nodeSel
    .on("click", (event, d) => {
      event.stopPropagation();
      if (viewMode === "book") {
        if (d.kind === "user") {
          selectedNodeId = "you";
          bookViewSourceId = null;
          d3.select("#view-toggle").text("View: all books");
          update(threshold);
          return;
        }
        bookViewSourceId = d.id;
        selectedNodeId = d.id;
        update(threshold);
        d3.select("#view-toggle").text("View: all books");
        return;
      }

      if (d.kind === "user") {
        selectedNodeId = null;
        pathLinks = [];
        update(threshold);
        return;
      }

      if (selectedNodeId === d.id) {
        selectedNodeId = null;
        pathLinks = [];
        update(threshold);
        return;
      }

      selectedNodeId = d.id;
      showShortestPath(d.id);
    })
    .select("circle")
    .attr("fill", d => {
      if (d.id === selectedNodeId) return "#d95f02";
      if (d.kind === "user") return "#6a3d9a";
      if (d.kind === "read") return "#2c7fb8";
      return "steelblue";
    });

  drawLinks(currentLinks);
  simulation.alpha(1).restart();
}

function ticked() {
  if (nodeSel) {
    nodeSel.attr("transform", d => {
      const radius = d.kind === "user" ? 18 : d.kind === "read" ? 16 : 14;
      d.x = Math.max(radius, Math.min(width - radius, d.x));
      d.y = Math.max(radius, Math.min(height - radius, d.y));
      return `translate(${d.x},${d.y})`;
    });
  }

  const now = performance.now();
  if (now - lastLinkDraw >= 50 || simulation.alpha() < 0.02) {
    drawLinks(currentLinks);
    lastLinkDraw = now;
  }
}

function drawLinks(links) {
  context.clearRect(0, 0, width, height);
  const segmentsByThreshold = new Map();
  const pathSegments = [];

  for (const link of links) {
    const sourceId = typeof link.source === "object"
      ? link.source.id
      : link.source;
    const targetId = typeof link.target === "object"
      ? link.target.id
      : link.target;
    const source = nodeById.get(String(sourceId));
    const target = nodeById.get(String(targetId));
    if (!source || !target ||
        !Number.isFinite(source.x) || !Number.isFinite(source.y) ||
        !Number.isFinite(target.x) || !Number.isFinite(target.y)) {
      continue;
    }

    const segment = [source.x, source.y, target.x, target.y];
    if (link.path) {
      pathSegments.push(segment);
    } else {
      const threshold = Math.round(link.threshold);
      if (!segmentsByThreshold.has(threshold)) {
        segmentsByThreshold.set(threshold, []);
      }
      segmentsByThreshold.get(threshold).push(segment);
    }
  }

  for (const [threshold, segments] of segmentsByThreshold) {
    context.beginPath();
    for (const [x1, y1, x2, y2] of segments) {
      context.moveTo(x1, y1);
      context.lineTo(x2, y2);
    }
    context.strokeStyle = d3.interpolateRdYlGn(threshold / 100);
    context.lineWidth = 0.6;
    context.globalAlpha = links.length > 100000
      ? 0.04
      : links.length > 10000
        ? 0.1
        : 0.25;
    context.stroke();
  }

  if (pathSegments.length) {
    context.beginPath();
    for (const [x1, y1, x2, y2] of pathSegments) {
      context.moveTo(x1, y1);
      context.lineTo(x2, y2);
    }
    context.strokeStyle = "#d95f02";
    context.lineWidth = 3;
    context.globalAlpha = 1;
    context.stroke();
  }
  context.globalAlpha = 1;
}

function drag(sim) {
  return d3.drag()
    .on("start", (e, d) => { if (!e.active) sim.alphaTarget(0.3).restart(); d.fx = d.x; d.fy = d.y; })
    .on("drag", (e, d) => {
      const radius = d.kind === "user" ? 18 : d.kind === "read" ? 16 : 14;
      d.fx = Math.max(radius, Math.min(width - radius, e.x));
      d.fy = Math.max(radius, Math.min(height - radius, e.y));
    })
    .on("end",   (e, d) => { if (!e.active) sim.alphaTarget(0); d.fx = null; d.fy = null; });
}

function setThreshold(value) {
  if (!Number.isFinite(value)) {
    return;
  }

  const threshold = Math.min(100, Math.max(90, value));
  d3.select("#seuil").property("value", threshold);
  d3.select("#seuil-number").property("value", threshold);
  d3.select("#val").text(String(threshold));
  update(threshold);
}

d3.select("#seuil").on("input", function () {
  setThreshold(+this.value);
});

d3.select("#seuil-number").on("input", function () {
  if (this.value !== "" && this.validity.valid) {
    setThreshold(+this.value);
  }
});

d3.select("#seuil-number").on("change", function () {
  if (this.value === "") {
    setThreshold(90);
  } else {
    setThreshold(+this.value);
  }
});

d3.select("#view-toggle").on("click", async () => {
  const threshold = +d3.select("#seuil").property("value");

  if (viewMode === "book") {
    viewMode = "person";
    bookViewSourceId = null;
    selectedNodeId = null;
    pathLinks = [];
    await loadDirectLinks();
    d3.select("#view-toggle").text("View: person");
  } else {
    viewMode = "book";
    bookViewSourceId = null;
    selectedNodeId = null;
    pathLinks = [];
    d3.select("#view-toggle").text("View: all books");
  }

  update(threshold);
});

svg.on("click", event => {
  if (event.target !== svg.node() || selectedNodeId === null) {
    return;
  }
  selectedNodeId = null;
  update(+d3.select("#seuil").property("value"));
});

window.addEventListener("resize", () => {
  width = graphElement.clientWidth;
  height = graphElement.clientHeight;
  resizeCanvas();
  simulation
    .force("center", d3.forceCenter(width / 2, height / 2))
    .alpha(0.3)
    .restart();
  drawLinks(currentLinks);
});

loadGraph();