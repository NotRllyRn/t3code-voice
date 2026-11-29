# Minimizing Upstream Footprint

`t3code-voice` tracks upstream `pingdotgg/t3code`. Every line changed in an upstream-owned file is a future merge-conflict surface; new fork-only files carry zero upstream diff.

## Methods to keep upstream diffs minimal

1. **Extract fork logic into new modules and hooks.** Keep upstream files to thin 1–3 line call sites or imports. Put fork-only helpers in dedicated files (e.g., `VoiceOrchestrationHelpers.ts`, `VoiceLaunchPolicy.ts`, `VoiceProviderInstanceHelpers.ts`, `useChatComposerLiveVoice.ts`, `scripts/lib/voice-build-*.ts`).
2. **Isolate fork tests in sibling suites.** Add fork tests in `*.voice.test.ts` or `*/voice/footprint/*.test.ts` files instead of appending cases to upstream `*.test.ts` files.
3. **Isolate fork i18n strings in overlay files.** Put fork translations in `apps/{web,mobile}/src/i18n/voice-translations/*.json` rather than editing upstream locale JSONs (`vp run i18n:check` fails on base/overlay key collisions).
4. **Preserve upstream migration filenames.** Never rename or renumber upstream migration files; keep original filenames intact and wire fork DB IDs in `apps/server/src/persistence/Migrations.ts`.
5. **Avoid drive-by edits in upstream files.** Do not reformat, reorder imports, rename symbols, or refactor surrounding code in upstream-owned files.

## Checking and reducing footprint

`scripts/fork-diff.py` measures committed changes in upstream-existing files against `FORK_RELEASE.upstream.sha` in `packages/shared/src/forkIdentity.ts` (new fork files are excluded):

```sh
python3 scripts/fork-diff.py --repo . --target HEAD --out /tmp/fork-diff-report
```

- **Committed trees only:** commit your work first (or pass `--target <ref>`); uncommitted edits are excluded.
- **Inspect top diffs:** check `/tmp/fork-diff-report/report.json` or open `report.html` (sorted by `added + removed` lines).
- **Shrink before finishing:** if any upstream file you touched gained non-trivial logic, tests, or strings, extract them into a new fork-only file and re-run `scripts/fork-diff.py` to confirm the diff dropped.
