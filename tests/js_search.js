// Usage: node tests/js_search.js <index.json> <query> [filters-json]  -> prints writeup ids (top 10) as JSON
const fs = require("fs");
const Core = require("../docs/js/search-core.js");
const [, , indexPath, query, filtersJson] = process.argv;
const records = JSON.parse(fs.readFileSync(indexPath, "utf8")).records;
const idx = Core.buildIndex(records);
const rows = Core.search(idx, records, query, filtersJson ? JSON.parse(filtersJson) : {}, null).slice(0, 10);
console.log(JSON.stringify(rows.map(r => [r.rec.writeup_id, Number(r.score.toFixed(9))])));
