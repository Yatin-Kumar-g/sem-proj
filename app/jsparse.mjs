import { parse } from "acorn";
import { readFileSync } from "node:fs";

function inspect(code) {
  const hits = [];
  let tree;
  try {
    tree = parse(code, {
      ecmaVersion: "latest",
      sourceType: "module",
      locations: true,
    });
  } catch {
    tree = parse(code, {
      ecmaVersion: "latest",
      sourceType: "script",
      locations: true,
    });
  }
  const pending = [tree];
  while (pending.length) {
    const node = pending.pop();
    const left = node.left;
    if (
      node.type === "AssignmentExpression" &&
      node.operator === "=" &&
      left?.type === "MemberExpression" &&
      !left.computed &&
      ["innerHTML", "outerHTML"].includes(left.property.name) &&
      node.right?.type !== "Literal"
    ) {
      hits.push({
        rule: "NF201",
        line: left.property.loc.start.line,
        end: node.loc.end.line,
        property: left.property.name,
        column: left.property.loc.start.column,
      });
    }
    if (node.type === "CallExpression") {
      if (
        node.callee.name === "eval" ||
        (node.callee.object?.name === "document" &&
          node.callee.property?.name === "write")
      ) {
        hits.push({
          rule: node.callee.name === "eval" ? "NF102" : "NF202",
          line: node.loc.start.line,
          end: node.loc.end.line,
        });
      }
    }
    for (const child of Object.values(node)) {
      if (Array.isArray(child)) {
        for (const item of child) if (item?.type) pending.push(item);
      } else if (child?.type) pending.push(child);
    }
  }
  return hits;
}
const files = JSON.parse(readFileSync(0, "utf8"));
const output = {};
for (const [path, code] of Object.entries(files)) {
  try {
    output[path] = { hits: inspect(code) };
  } catch (error) {
    output[path] = { error: String(error.message).slice(0, 180) };
  }
}
process.stdout.write(JSON.stringify(output));
