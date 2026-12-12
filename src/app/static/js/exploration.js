const svg = d3.select("svg");
let width = svg.node().clientWidth;
let height = svg.node().clientHeight;

const ringLayer = svg.append("g").attr("class", "similarity-rings");
const linkLayer = svg.append("g").attr("stroke", "#999");
const nodeLayer = svg.append("g");

const MAX_DISPLAYED_BOOKS = 20;
const SIMILARITY_LEVELS = [0.95, 0.9, 0.8, 0.7, 0.5];
let books = [];
let nodes = [];
let linkSel = null;
let nodeSel = null;
let readBookIds = new Set();
let directLinks = [];

function getRingRadius(similarity) {
  const maxRadius = Math.max(0, Math.min(width, height) / 2 - 50);
  const innerRadius = maxRadius * 0.15;
  const outerRadius = maxRadius * 0.9;
  const position = (0.95 - similarity) / (0.95 - 0.5);
  return Math.max(0, Math.min(maxRadius, innerRadius + position * (outerRadius - innerRadius)));
}

function createRadialForce() {
  return d3.forceRadial(
    d => d.kind === "user" ? 0 : getRingRadius(d.similarity),
    width / 2,
    height / 2
  ).strength(d => d.kind === "user" ? 0 : 0.8);
}

const simulation = d3.forceSimulation(nodes)
  .force("link", d3.forceLink().id(d => d.id).distance(d => 50 + (1 - d.similarity) * 250).strength(0.05))
  .force("charge", d3.forceManyBody().strength(-30))
  .force("radial", createRadialForce())
  .on("tick", ticked);

function getBookId(name) {
  const match = /^(?:book_)?(\d+)(?:\.txt)?$/.exec(String(name));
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

function randomSample(items, count) {
  const shuffled = [...items];
  for (let index = shuffled.length - 1; index > 0; index--) {
    const swapIndex = Math.floor(Math.random() * (index + 1));
    [shuffled[index], shuffled[swapIndex]] = [shuffled[swapIndex], shuffled[index]];
  }
  return shuffled.slice(0, count);
}

async function loadGraph() {
  try {
    const booksResponse = await apiFetch("/api/books");
    const booksData = await booksResponse.json();
    books = randomSample(booksData.books
      .map(book => {
        const id = getBookId(book.name);
        return id === null ? null : {
          id: String(id),
          title: book.title,
        };
      })
      .filter(book => book !== null), MAX_DISPLAYED_BOOKS);

    const readBooksResponse = await apiFetch("/api/read-books");
    const readBooksData = await readBooksResponse.json();
    readBookIds = new Set(
      readBooksData
        .map(book => getBookId(book.id))
        .filter(id => id !== null)
        .map(String)
    );

    nodes = [
      { id: "you", title: "Moi", kind: "user", fx: width / 2, fy: height / 2 },
      ...books.map(book => ({
        ...book,
        similarity: 0,
        kind: readBookIds.has(book.id) ? "read" : "book",
      })),
    ];

    await loadDirectLinks();
    const similaritiesByBookId = new Map(
      directLinks.map(link => [link.target, link.similarity])
    );
    nodes.forEach(node => {
      if (node.kind !== "user") {
        node.similarity = similaritiesByBookId.get(node.id);
      }
    });
    simulation.nodes(nodes);
    update();
  } catch (error) {
    console.error("Unable to load the graph:", error);
  }
}

async function loadDirectLinks() {
  if (readBookIds.size === 0) {
    directLinks = books.map(book => ({
      source: "you",
      target: book.id,
      similarity: 0,
    }));
    return;
  }

  const params = new URLSearchParams();
  for (const readBookId of readBookIds) {
    params.append("read_book_ids", readBookId);
  }

  const response = await apiFetch(`/api/similarities/you?${params.toString()}`);
  if (!response.ok) {
    throw new Error("Unable to calculate similarities for you");
  }
  const data = await response.json();
  if (!response.ok || !Array.isArray(data.links)) {
    throw new Error("Unable to calculate similarities for you");
  }

  const similaritiesByBookId = new Map(
    data.links.map(link => [String(link.target), link.similar_percent])
  );
  directLinks = books.map(book => {
    const similarity = similaritiesByBookId.get(book.id);
    if (!Number.isFinite(similarity) || similarity < 0 || similarity > 1) {
      throw new Error(`Missing or invalid similarity for book ${book.id}`);
    }

    return {
      source: "you",
      target: book.id,
      similarity,
    };
  });
}

function drawSimilarityRings() {
  const centerX = width / 2;
  const centerY = height / 2;
  ringLayer.selectAll("circle")
    .data(SIMILARITY_LEVELS)
    .join("circle")
    .attr("cx", centerX)
    .attr("cy", centerY)
    .attr("r", getRingRadius)
    .attr("fill", "none")
    .attr("stroke", "#888")
    .attr("stroke-width", 1)
    .attr("stroke-dasharray", "4 4");

  ringLayer.selectAll("text")
    .data(SIMILARITY_LEVELS)
    .join("text")
    .attr("x", centerX)
    .attr("y", threshold => centerY - getRingRadius(threshold) - 5)
    .attr("text-anchor", "middle")
    .attr("fill", "#555")
    .attr("font-weight", "bold")
    .text(threshold => `${Math.round(threshold * 100)} %`);
}

function update() {
  drawSimilarityRings();
  const links = directLinks.map(link => ({ ...link }));

  linkSel = linkLayer.selectAll("line")
    .data(links)
    .join("line")
    .attr("stroke-width", d => 3 + d.similarity * 3)
    .attr("stroke", d => d3.interpolateRdYlGn(d.similarity))
    .attr("title", d =>
      `Similarity: ${(d.similarity * 100).toFixed(1)}%`
    );

  nodeSel = nodeLayer.selectAll("g")
    .data(nodes, d => d.id)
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
      g.append("text").attr("dy", 28).attr("text-anchor", "middle").text(d => d.title)
        .each(function (d) {
          // Clic sur le titre : fenêtre de description du livre
          if (d.kind !== "user" && window.BookModal) window.BookModal.attach(this, d.id);
        });
      return g;
    });

  nodeSel.select("circle")
    .attr("fill", d => {
      if (d.kind === "user") return "#6a3d9a";
      if (d.kind === "read") return "#2c7fb8";
      return "steelblue";
    });

  nodeSel
    .attr("cursor", d => d.kind === "user" ? "default" : "pointer")
    .on("click", (event, d) => {
      if (d.kind === "user") {
        return;
      }

      event.stopPropagation();
      const link = directLinks.find(item => item.target === d.id);
      if (!link) {
        return;
      }

      window.parent.postMessage({
        type: "exploration-book-selected",
        bookId: d.id,
        similarity: link.similarity,
      }, window.location.origin);
    });

  simulation.force("link").links(links);
  simulation.alpha(1).restart();
}

function ticked() {
  if (linkSel) {
    linkSel
      .attr("x1", d => d.source.x).attr("y1", d => d.source.y)
      .attr("x2", d => d.target.x).attr("y2", d => d.target.y);
  }
  if (nodeSel) {
    nodeSel.attr("transform", d => {
      const radius = d.kind === "user" ? 18 : d.kind === "read" ? 16 : 14;
      d.x = Math.max(radius, Math.min(width - radius, d.x));
      d.y = Math.max(radius, Math.min(height - radius, d.y));
      return `translate(${d.x},${d.y})`;
    });
  }
}

function drag(sim) {
  return d3.drag()
    .filter((e, d) => d.kind !== "user")
    .on("start", (e, d) => { if (!e.active) sim.alphaTarget(0.3).restart(); d.fx = d.x; d.fy = d.y; })
    .on("drag", (e, d) => {
      const radius = d.kind === "user" ? 18 : d.kind === "read" ? 16 : 14;
      d.fx = Math.max(radius, Math.min(width - radius, e.x));
      d.fy = Math.max(radius, Math.min(height - radius, e.y));
    })
    .on("end",   (e, d) => { if (!e.active) sim.alphaTarget(0); d.fx = null; d.fy = null; });
}

window.addEventListener("resize", () => {
  width = svg.node().clientWidth;
  height = svg.node().clientHeight;
  const userNode = nodes.find(node => node.kind === "user");
  if (userNode) {
    userNode.x = userNode.fx = width / 2;
    userNode.y = userNode.fy = height / 2;
  }
  drawSimilarityRings();
  simulation
    .force("radial", createRadialForce())
    .alpha(0.3)
    .restart();
});

loadGraph();
