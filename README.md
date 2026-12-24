# parib

parib handles heading levels for HTML pages with no configuration and no third-party packages.

parib - heading levels for HTML pages, in TypeScript

## More docs

- [Usage](./USAGE.md)
- [Design](./DESIGN.md)

## Getting it

```sh
npm install github:gomyx/parib
```

Single file, standard library only. Works on Node 20 or newer.

## Running it

```sh
npx parib sample.html
```

From code:

```ts
import { run } from "./index";

process.exitCode = run(["--write", "sample.html"]);
```

Exit codes: 0 clean, 1 findings, 2 unreadable input.

## Flags

| Option | Effect |
|---|---|
| `--fail-fast` | stop at the first finding |
| `--limit N` | inspect at most N pages |
| `--write` | save a repaired copy as <input>.fixed |
| `-` | read from stdin |
| `--format ndjson` | one JSON object per finding |

## Motivation

Background. Inline event handlers block a strict content security policy. On top of that, heading levels are often skipped, which hurts navigation for screen readers.

## What it catches

- Relative links resolve against the base element when one is present.
- Browsers repair broken markup differently than strict parsers.
- The lang attribute affects hyphenation and screen reader voice.

## Questions

**Why one file?**
So it can be vendored into a repo and reviewed in a few minutes.

**Does it work in pipelines?**
That is the main use. Check the exit code, or parse the ndjson.

**Will it modify my HTML pages?**
No. `--write` creates a separate file and leaves the original alone.

**Is the ordering deterministic?**
Findings are ordered by position, then by rule name.


## Helping out

Patches with a fixture are easy to merge.

## Notes on HTML pages

Inline event handlers block a strict content security policy. Heading levels are often skipped, which hurts navigation for screen readers. Relative links resolve against the base element when one is present. Browsers repair broken markup differently than strict parsers. The lang attribute affects hyphenation and screen reader voice. A canonical link only helps when it points to a reachable page.

## Sample output

```
parib [note] page #1: inline event handlers block a strict content security policy
parib [note] page #2: heading levels are often skipped, which hurts navigation for
parib [repair] page #3: relative links resolve against the base element when one is 
parib [repair] page #4: browsers repair broken markup differently than strict parser
parib [pass] page #5: the lang attribute affects hyphenation and screen reader voi
parib [repair] page #6: a canonical link only helps when it points to a reachable pa
```

## Tests

Each rule has a fixture under tests/ and an expected report; the runner diffs them exactly. A fixed bug gets a new fixture.

## Choices made

Findings go to stdout, diagnostics to stderr. Flags only, no config file. Output is ordered and reproducible.

## History

- main: work in progress.
