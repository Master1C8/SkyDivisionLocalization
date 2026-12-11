# Sky Division Russian localization

## Current checkpoint

December 11, 2026. Target: Russian (`ru`) standard localization for Sky Division 18.0. Source: Latin American Spanish from the original, read-only `~/Downloads/skydivision.app` bundle. The game configuration reports version `18`. The bundled engine identifies itself as Ren’Py `8.4.0.25052403` nightly. The canonical SiteForMods draft lists `en`, `es-419`, and `ar` as official locales, so Russian remains eligible. The translation project is this Desktop checkout.

| Locale | Phase | Translated / total | Glossary | Editorial | Fonts | Textures | Build | Runtime | Visual | Screenshot upload | Screenshot review | Release | Blocker and next action |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| ru | probe | 0 / inventory pending | Existing layer verified locally and published | Not started | Default font lacks Russian. A bundled font covers the sample statically | Inventory pending | Not run | Not run | Not run | Out of scope | Out of scope | Not started | Await the owner's decision on proceeding with static-only evidence, then build the source inventory if authorized. |

The reviewed 87-entry Russian glossary is pinned to SiteForMods commit `061682935aebef8f82ab6ccd08547eafb82c0779`, canonical source fingerprint `c643bd5dbbadfa12c9508a8008755ee3d15a8362b4c5acc0112af8c5e6ea3413` and compact Russian layer SHA-256 `0f3b4dd469bd63ac2728f9a74315d618d0279ad8e428eb3a0772f7b09af0f129`. See `data/games/sky-division/glossary-translation-review.md` in the master checkout. Preserve scene-specific gender uncertainty and reveal timing. Glossary terms are not a substitute for the complete source inventory.

## Static feasibility evidence

| Surface | Observed path and requirement | Result |
| --- | --- | --- |
| Dialogue, speaker names, menus and choices | `gui.rpy` sets their main font roles to `futurarener.regular.otf`. The configured face covers 4 of 70 checked characters and zero of the 66 Russian upper- and lowercase letters, including Ё and ё. | Existing font path fails static Russian coverage. |
| Bundled alternative | `renpy/common/DejaVuSans.ttf` covers all 70 checked letters and punctuation characters by `fc-query --format '%{charset}'`. A Russian-scoped font binding is a candidate. | Cmap coverage verified. Layout, glyph display, wrapping and save/choice progression remain unverified. |
| Native language routing | `screens.rpy` lines 310–314 expose English, Spanish and Arabic. There is no visible `Language("ruso")` action there. The game includes a Ren’Py translation tree under `tl/ruso`. | A native Russian language route is a candidate that needs a binding and validation. |
| Bundled Russian strings | Static scan of 35 `.rpy` files under `tl/ruso`: 11,749 dialogue blocks and 575 `new` strings, with zero populated targets. The English layer has 5,591 unique block IDs absent from that Russian template, which is evidence of template drift, not a canonical coverage denominator. | Treat the bundled Russian files as scaffold. Extract the canonical inventory from the Spanish base scripts. |

Probe inputs, SHA-256:

- `game/gui.rpy` `61bd69627a34fe3e123340332c58b8e03c0b24fcc9bfc96803173674cba6ecb5`
- `game/screens.rpy` `b14a30023dac6e3e51a6d6d0e8cd8f963d833ef3e987e75cea37561ba11414c1`
- `game/options.rpy` `67355b789a5badfebbab9f6df62e132100bd7767b829c42089ccbfafdbfebc5b`
- `game/script.rpy` `d772b62abbf033d17354abdc69b0a769b2495e175a5c81bd4ffeb7b25d7f3dbe`
- `game/futurarener.regular.otf` `6f26f2a2831e4840a4ed6760fca9d3a883a5350c8a6f75f439a23817748b720c`
- `renpy/common/DejaVuSans.ttf` `3fdf69cabf06049ea70a00b5919340e2ce1e6d02b0cc3c4b44fb6801bd1e0d22`

## Process binding

Use the shared stage IDs in SiteForMods `tools/codex-skills/shared/ROUTING.md` (`75fac761503c8cfdeee6281629fa158ce6661f8acaf02e225cee4a66861aa093`), `CHECKPOINT.md` (`fdb88111908321723457532f3e282ac71af8748723db955d6fd21cc3c6ea4712`) and `EARLY-PROBE.md` (`834ea4fe965447f00c59680d149fc1445fe08b8f042f30c99a0504354c9bc237`). The local instruction documents are `~/.codex/instructions/game-localization-prompt.md` (`d32a7f54b3a0634fb31b1c510249eb219e101076cd41cef140636b435e3bae4e`) and `game-localization-audit-workflow.md` (`3fa62673e36744beab611c70ae3720ccbfc15ce39e7443db7cd97dbfeaa9a129`).

The `scope` stage confirms the local read-only source bundle, the target language and the reviewed glossary. The `probe` stage uses static script inspection and local font coverage. CLI localization is text-only. No instance of the game, engine, installer or runtime may be run in this workflow. The eventual corpus, ID mapping, full preserve-exactly set, special-scene registry, adaptation recipe and checks are pending until the `source` stage. Use `./vnrevival glossary work sky-division ru` and `./vnrevival glossary check` in the master checkout for the `glossary` stage. Follow the universal semantic and independent-diff protocol at `editorial`. The `resources`, `package`, `runtime`, `screenshot-upload`, `screenshot-review` and `delivery` gates are tracked separately. Production game publication, visibility, deployment and mod upload are outside this task.

Coordinator verified as GPT-6.2 Sol (medium) from the current turn journal. Existing localization reviewed from local files only. No additional model calls, game execution or translation generation were launched.

A bounded byte-preserving text round trip decoded and re-encoded one quoted UTF-8 field per surface in memory and compared the complete source file afterward. The untouched source still matches the hashes above. Cases: dialogue `script.rpy:2174`, choice `script.rpy:2139` and language menu `screens.rpy:312`. The dialogue speaker code can abut the opening quote, so a future extractor must accept that form. This test did not compile, package, run or render a locale.
