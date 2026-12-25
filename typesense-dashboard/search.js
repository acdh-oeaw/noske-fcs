const TYPESENSE_SEARCH_KEY = "yyUB33chBqZDfJzNvcUTFueU3zpH4NW0";
const TYPESENSE_SERVER = {
  apiKey: TYPESENSE_SEARCH_KEY,
  nodes: [{ host: "localhost", port: 8108, protocol: "http" }],
  connectionTimeoutSeconds: 30,
};
const COLLECTION = "united_corpora";
const SIMILAR_K = 100;

const QUERY_BY = {
  keyword: "doc_text",
  semantic: "embedding",
  hybrid: "doc_text,embedding",
};

const state = { mode: "keyword", similarTo: null };

function searchParameters() {
  const params = {
    query_by: QUERY_BY[state.mode],
    exclude_fields: "embedding",
  };
  if (state.similarTo) {
    params.query_by = "doc_text";
    params.vector_query = `embedding:([], id: ${state.similarTo.id}, k: ${SIMILAR_K})`;
  }
  return params;
}

function adapterConfiguration() {
  return {
    server: TYPESENSE_SERVER,
    additionalSearchParameters: searchParameters(),
  };
}

const adapter = new TypesenseInstantSearchAdapter(adapterConfiguration());

const search = instantsearch({
  indexName: COLLECTION,
  searchClient: adapter.searchClient,
  future: { preserveSharedStateOnUnmount: true },
});

function applyParameters({ resetQuery = false } = {}) {
  adapter.updateConfiguration(adapterConfiguration());
  adapter.clearCache();
  const helper = search.helper;
  if (resetQuery) helper.setQuery("");
  helper.setPage(0).search();
}

const banner = document.getElementById("similar-banner");

function showSimilar(hit) {
  state.similarTo = { id: hit.id, text: hit.doc_text };
  document.getElementById("similar-text").textContent = hit.doc_text;
  banner.classList.remove("d-none");
  applyParameters({ resetQuery: true });
  window.scrollTo({ top: 0, behavior: "smooth" });
}

function clearSimilar() {
  if (!state.similarTo) return false;
  state.similarTo = null;
  banner.classList.add("d-none");
  return true;
}

document.getElementById("similar-clear").addEventListener("click", () => {
  if (clearSimilar()) applyParameters();
});

document.querySelectorAll("#mode input[name=mode]").forEach((input) => {
  input.addEventListener("change", (e) => {
    state.mode = e.target.value;
    clearSimilar();
    applyParameters();
  });
});

function formatDistance(hit) {
  return typeof hit.vector_distance === "number"
    ? `distance ${hit.vector_distance.toFixed(3)}`
    : "";
}

search.addWidgets([
  instantsearch.widgets.searchBox({
    container: "#searchbox",
    placeholder: "Search sentences …",
    showReset: true,
    queryHook(query, refine) {
      // typing a new query leaves the "similar sentences" view
      if (clearSimilar()) adapter.updateConfiguration(adapterConfiguration());
      refine(query);
    },
  }),
  instantsearch.widgets.stats({ container: "#stats" }),
  instantsearch.widgets.hitsPerPage({
    container: "#hits-per-page",
    items: [
      { label: "20 per page", value: 20, default: true },
      { label: "50 per page", value: 50 },
      { label: "100 per page", value: 100 },
    ],
  }),
  instantsearch.widgets.clearRefinements({
    container: "#clear-refinements",
    templates: { resetLabel: "Clear filters" },
  }),
  instantsearch.widgets.currentRefinements({ container: "#current-refinements" }),
  instantsearch.widgets.refinementList({
    container: "#facet-project",
    attribute: "project_title",
    limit: 10,
    showMore: true,
    showMoreLimit: 50,
  }),
  instantsearch.widgets.refinementList({
    container: "#facet-lang",
    attribute: "doc_lang",
    limit: 10,
    showMore: true,
  }),
  instantsearch.widgets.refinementList({
    container: "#facet-doc",
    attribute: "doc_title",
    searchable: true,
    searchablePlaceholder: "Filter documents …",
    limit: 10,
    showMore: true,
    showMoreLimit: 100,
  }),
  instantsearch.widgets.hits({
    container: "#hits",
    templates: {
      empty: (results, { html }) =>
        html`<p class="text-muted">No sentences found for <q>${results.query}</q>.</p>`,
      item(hit, { html, components }) {
        const highlighted = hit._highlightResult && hit._highlightResult.doc_text;
        const text = highlighted
          ? components.Highlight({ hit, attribute: "doc_text" })
          : hit.doc_text;
        return html`
          <article class="hit">
            <p class="hit-text mb-2">${text}</p>
            <div class="hit-meta small text-muted">
              <a href=${hit.doc_url} target="_blank" rel="noopener">${hit.doc_title}</a>
              <span class="mx-1">·</span>
              <a href=${hit.project_url} target="_blank" rel="noopener">${hit.project_title}</a>
              <span class="badge text-bg-light ms-2">${hit.doc_lang}</span>
              <span class="ms-2">${formatDistance(hit)}</span>
            </div>
            <button type="button" class="btn btn-sm btn-outline-primary mt-2"
              onClick=${() => showSimilar(hit)}>Similar sentences</button>
          </article>`;
      },
    },
  }),
  instantsearch.widgets.pagination({ container: "#pagination" }),
]);

search.start();
