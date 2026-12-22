import deckyPlugin from "@decky/rollup";
import { fileURLToPath } from "node:url";

const manifest = JSON.stringify(fileURLToPath(new URL("src/manifest.ts", import.meta.url)));

export default deckyPlugin({
  plugins: [
    {
      // Decky's library builds the name from plugin.json into the page. Ours is read when
      // the page is loaded, see src/manifest.ts.
      name: "name-from-address",
      transform(code, id) {
        if (!id.endsWith("/@decky/api/dist/index.js")) return null;
        const own = code.replace("'@decky/manifest'", manifest);
        if (own === code) this.error("@decky/api asks for its name in another way now");
        return { code: own, map: null };
      },
    },
  ],
});
