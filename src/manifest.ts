// The name Decky knows this copy of the app by, read from the address it loads the page
// from. Every call to the backend goes by it. It can be the old name, see rename.py, so it
// must not be built into the page. rollup.config.js puts this in place of Decky's own way.
// The same file in all our apps.
import { name as given } from "../plugin.json";

const inAddress = /\/plugins\/([^/]+)\/dist\//.exec(import.meta.url)?.[1];

export default { name: inAddress ? decodeURIComponent(inAddress) : given };
