// Puts the built page where `foretell serve` finds it.
import { cpSync, rmSync } from "node:fs";

const target = "../src/foretell/web";
rmSync(target, { recursive: true, force: true });
cpSync("out", target, { recursive: true });
