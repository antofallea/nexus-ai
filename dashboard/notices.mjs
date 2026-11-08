import { readFileSync, writeFileSync } from "node:fs";
const names = [
  "react",
  "react-dom",
  "scheduler",
  "lucide-react",
  "@fontsource-variable/manrope",
  "@fontsource/ibm-plex-mono",
];
const notices = names.map(
  (name) =>
    name + "\n\n" + readFileSync("node_modules/" + name + "/LICENSE", "utf8"),
);
writeFileSync("../src/nexus_ai/static/NOTICES.txt", notices.join("\n\n"));
