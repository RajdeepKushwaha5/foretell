// The numbers on the front page come from the saved runs, never from typing them in.
import { copyFileSync } from "node:fs";

for (const name of ["measurements.json", "attacks.json"]) copyFileSync(`../src/foretell/data/${name}`, `lib/${name}`);
