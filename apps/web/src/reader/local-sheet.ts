// Local attachments are never document sources. Accept a small, explicit CSV
// subset so a displayed data row always has one unambiguous physical line.
export type LocalSheet = {
  digest: string;
  columns: string[];
  trailing?: number;
  rows: string[][];
};
export const maxBytes = 4 * 1024 * 1024;
const maxColumns = 64,
  maxRows = 25000,
  maxCells = 250000,
  maxField = 512;

export class InvalidSheet extends Error {}

function fail(reason: string): never {
  throw new InvalidSheet(reason);
}

export async function fingerprint(bytes: ArrayBuffer) {
  if (!globalThis.crypto?.subtle)
    fail("请用本机地址或 HTTPS 打开工作台，才能核对文件指纹。");
  const hash = await crypto.subtle.digest("SHA-256", bytes);
  return Array.from(new Uint8Array(hash), (b) =>
    b.toString(16).padStart(2, "0"),
  ).join("");
}

function fields(line: string, number: number) {
  if (!line.trim()) fail("第 " + number + " 行为空。请核对原始表格。");
  if (/[\p{Cc}\p{Cf}\p{Zl}\p{Zp}]/u.test(line))
    fail(
      "第 " + number + " 行含控制符或不可见格式。仅支持逗号分隔的单行记录。",
    );
  const result: string[] = [];
  let i = 0;
  while (i <= line.length) {
    if (result.length >= maxColumns) fail("表格最多可有 64 列。");
    let value = "";
    const broken = () =>
      fail("第 " + number + " 行有未配对的引号或跨行单元格。");
    if (line[i] === '"') {
      i++;
      for (;;) {
        const next = line.indexOf('"', i);
        if (next < 0) broken();
        value += line.slice(i, next);
        i = next + 1;
        if (line[i] !== '"') break;
        value += '"';
        i++;
        if (value.length > maxField) fail("单元格超过 512 字符。");
      }
      if (i < line.length && line[i] !== ",") broken();
    } else {
      const next = line.indexOf(",", i);
      value = line.slice(i, next < 0 ? line.length : next);
      if (value.includes('"')) broken();
      i += value.length;
    }
    if (value.length > maxField) fail("单元格超过 512 字符。");
    result.push(value);
    i++;
  }
  return result;
}

export async function readSheet(
  bytes: ArrayBuffer,
  expected?: string,
  purpose: "pair" | "runs" = "pair",
): Promise<LocalSheet> {
  if (!bytes.byteLength || bytes.byteLength > maxBytes)
    fail("请选择非空、最大 4 MiB 的 CSV。");
  const digest = await fingerprint(bytes);
  if (expected && expected !== digest)
    fail("文件内容与保存时不同。请选回原表，或另做一次核对。");
  let text: string;
  try {
    text = new TextDecoder("utf-8", { fatal: true }).decode(bytes);
  } catch {
    fail("无法按 UTF-8 读取。请检查 CSV 编码。");
  }
  const lines = text.split(/\r?\n/, maxRows + 3);
  if (lines.at(-1) === "") lines.pop();
  if (lines.length < 2) fail("需要首行列名和至少一条记录。");
  if (lines.length > maxRows + 1)
    fail("最多核对 25,000 条记录，不会截取前几行。");
  const columns = fields(lines[0], 1);
  if (purpose === "pair" && columns.length < 3)
    fail("至少需要样本编号和两列读数，请用逗号分隔。");
  if (columns.some((x) => !x.trim() || x.trim() !== x || x.length > 80))
    fail("列名请使用 1 至 80 个字符，首尾不要留空。");
  if (
    new Set(columns.map((x) => x.normalize("NFKC").toLowerCase())).size !==
    columns.length
  )
    fail("存在重名列。请在原表中明确每一列的含义。");
  if ((lines.length - 1) * columns.length > maxCells)
    fail("表格超过 250,000 个数据格，不会抽样。");
  // Count the optional final newline separately from wholly empty records.
  // A one-column file may have a missing last value. Never drop that row.
  const physical = lines.length;
  if (purpose === "runs" && columns.length > 1) {
    while (lines.length > 1 && lines.at(-1) === "") lines.pop();
    if (lines.length < 2) fail("表头后只有空行。请核对原表。");
  }
  const trailing = physical - lines.length;
  const rows = lines.slice(1).map((line, i) => {
    const row = fields(line, i + 2);
    if (row.length !== columns.length)
      fail("第 " + (i + 2) + " 行与表头列数不同。");
    return row;
  });
  return { digest, columns, rows, ...(trailing ? { trailing } : {}) };
}
