/** Keep PDF.js assets and their license aligned with the pinned web dependency.
 * The direct web build must also work without a Python launcher.
 */
import {
  copyFileSync,
  existsSync,
  lstatSync,
  mkdirSync,
  readFileSync,
  readdirSync,
} from "node:fs";
import console from "node:console";
import { URL } from "node:url";
import { join } from "node:path";
import { fileURLToPath } from "node:url";

const root = fileURLToPath(new URL("./", import.meta.url));
const source = join(root, "node_modules", "pdfjs-dist");
const target = join(root, "public", "pdfjs");

function check(path) {
  if (existsSync(path) && lstatSync(path).isSymbolicLink())
    throw new Error("pdfjs_asset_link");
}
let inspected = 0;
let copied = 0;
function sync(path) {
  const input = join(source, path);
  const output = join(target, path);
  check(output);
  const stat = lstatSync(input);
  if (stat.isDirectory()) {
    mkdirSync(output, { recursive: true });
    const files = readdirSync(input);
    if (files.length === 0) throw new Error("pdfjs_asset_empty");
    for (const name of files) sync(join(path, name));
  } else {
    if (!stat.isFile() || !stat.size) throw new Error("pdfjs_invalid_asset");
    inspected++;
    if (
      !existsSync(output) ||
      !readFileSync(input).equals(readFileSync(output))
    ) {
      copyFileSync(input, output);
      copied++;
    }
  }
}
check(join(root, "public"));
check(target);
for (const item of ["cmaps", "standard_fonts", "wasm", "LICENSE"]) sync(item);
for (const name of ["UniGB-UCS2-H.bcmap", "Adobe-GB1-UCS2.bcmap"]) {
  if (!existsSync(join(source, "cmaps", name)))
    throw new Error("pdfjs_missing_map");
}
console.log("PDF.js", inspected, "assets checked,", copied, "updated");
