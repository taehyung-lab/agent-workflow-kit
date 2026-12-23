import { readFileSync, writeFileSync } from "node:fs";
import { fileURLToPath } from "node:url";

const path = () => process.env.GEAR_DATA ?? fileURLToPath(new URL("../data.json", import.meta.url));

export const load = () => JSON.parse(readFileSync(path(), "utf8"));
export const save = (data) => writeFileSync(path(), JSON.stringify(data, null, 2) + "\n");
