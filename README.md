# Sky Division Russian localization

## Current checkpoint

December 11, 2026. Target: Russian (`ru`) standard localization for Sky Division 18.0. Source: Latin American Spanish from the original, read-only `~/Downloads/skydivision.app` bundle. The game configuration reports version `18`. The bundled engine identifies itself as Ren’Py `8.4.0.25052403` nightly. The canonical SiteForMods draft lists `en`, `es-419`, and `ar` as official locales, so Russian remains eligible. The translation project is this Desktop checkout.

| Locale | Phase | Translated / total | Glossary | Editorial | Fonts | Textures | Build | Runtime | Visual | Screenshot upload | Screenshot review | Release | Blocker and next action |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| ru | local macOS build launched | 14,340 / 14,340 script occurrences | Pinned 87-entry Russian layer | Clean independent 76-position delta | DejaVu Sans coverage and rendered Cyrillic confirmed | Original artwork retained by owner request | Local app built | Russian opening narration and quick menu confirmed | One live frame inspected | Out of scope | Out of scope | Local app | Full gameplay and menu coverage remain untested. |

The reviewed 87-entry Russian glossary is pinned to SiteForMods commit `061682935aebef8f82ab6ccd08547eafb82c0779`, canonical source fingerprint `c643bd5dbbadfa12c9508a8008755ee3d15a8362b4c5acc0112af8c5e6ea3413` and compact Russian layer SHA-256 `0f3b4dd469bd63ac2728f9a74315d618d0279ad8e428eb3a0772f7b09af0f129`. See `data/games/sky-division/glossary-translation-review.md` in the master checkout. Preserve scene-specific gender uncertainty and reveal timing. Glossary terms are not a substitute for the complete source inventory.

## macOS language installer

Open **Sky Division Language Installer.app** with the original Sky Division 18
macOS app in Downloads or Applications. If discovery fails, select the original app.
The installer creates a separate **Sky Division VN Revival** game beside itself,
then offers **Launch game**. In the game, choose **Languages** to switch among
28 VN Revival translations, including the edited English edition, and the
official Spanish and Arabic packs. A fresh installation
starts in Russian. Ren’Py stores its language preference and saves in the
separate `~/Library/RenPy/skydivision2-1714112738-vnrevival/` profile.

To build the installer, use the original game bundle, Python 3, Fontconfig
(`fc-query`) and the Apple command-line tools on macOS. The build produces a
universal, ad hoc signed installer for macOS 14 or later.

```sh
installer/build-app.sh ~/Downloads/skydivision.app
```

To build the VN Revival release ZIP, run the following from a clean revision
already available on the canonical public GitHub branch.

```sh
installer/build-release.sh ~/Downloads/skydivision.app
```

An optional second argument selects an empty output directory. The installer
checks the exact version 18 source and archive hashes. It installs by staging a
copy and publishing it in a single rename. A second installation verifies and
reuses the same copy. It reports a conflict if the destination contains different
files. The installer uses the fonts provided by the game and the macOS system
font paths listed in `installer/build-payload.py`. The packaging step checks
the locale glyph requirements using those faces. It regenerates the language
pack from the accepted editable corpora and the original app. The existing
English, Latin American Spanish and Arabic source files are copied byte for byte.
The English menu entry selects the community layer. The Arabic menu entry uses
the game's official pack by owner request. macOS can ask for approval in
**System Settings → Privacy & Security** when opening the locally signed game
for the first time.

The installer retains the SwiftUI automatic installation and launch flow from
StardewTranslationInstaller revision
`f873861f909895e92f0b49091b374b8ac2900e54`. Sky Division supplies its own
bundle discovery, verified Ren’Py payload, staging destination, launch target
and native language menu. The original game is a build and installation input.

## Windows language installer

Extract the published Windows ZIP and open **Sky Division Language Installer.exe**.
Supported originals are the developer's itch.io Sky Division 18.0 PC bundle
(`skydivision-18-pc.zip`) and Steam build `21344049`. If discovery fails, select the folder that contains
`skydivision.exe`. The installer verifies the original scripts and creates a separate
copy in `%LOCALAPPDATA%\VN Revival\Sky Division`. Choose **Languages** in the game
to switch languages. The localized copy uses its own Ren’Py save profile.

The x64 installer reuses the native window and PowerShell handoff from
StardewTranslationInstaller revision `f873861f909895e92f0b49091b374b8ac2900e54`.
It uses the same accepted translation inputs and locale picker as the macOS release.
Windows builds require the MinGW-w64 cross-compiler and resource compiler,
Python 3 and Fontconfig. The Windows build recipe fetches and verifies the
open font dependencies recorded in `installer/windows/font-pins.json`.
The original PC archive used for this build has SHA-256
`9babe3935f544c3f9d58b0fe53e5beb868253b8a49d20445689f537b242911b6`.
The Windows recipe uses the itch.io archive as its build input. Steam-specific
SHA-256 fingerprints were checked against Steam depot `2337761`, manifest
`6744715106421705295`, and are recorded in `installer/windows/steam-pins.json`.

```sh
installer/build-release.sh --windows /path/to/skydivision-18-pc
```

## Local macOS build

Rebuild from the original 18.0 app into a new output path.

```sh
python3 -B tools/build-ru-app.py ~/Downloads/skydivision.app "dist/Sky Division RU.app"
open "dist/Sky Division RU.app"
```

The builder reconstructs the Spanish inventory, native bindings, and accepted Russian editorial snapshot. It verifies the native export against the clean independent review before applying the activation edits to a staged app. The build starts in Russian on a fresh profile, keeps the in-game language selector, and stores its local saves under `~/Library/RenPy/skydivision2-1714112738-ru/`.

The builder applies `data/ru-runtime-fixes.json` after the reviewed activation edits. Its pinned replacements give the shared dialogue window at least 416 virtual pixels of height and outline its text for contrast. Day 6 records the outcome when the player gathers red fruit. Day 8 sends a renewed search back to its own foraging label. In both chapters, the expired search returns once a replacement search finishes. Defaults cover saved games that lack the two state variables.

On December 12, 2026 all 1,225 source image files matched the repaired build byte for byte. The opening capture under `work/ru-launch-20261212/` verified Russian narration, the «Игрок» player-name substitution and visible quick-menu labels.

An accelerated replay of the repaired app reached the end of Day 30 with 12,087 dialogue widgets. The two regression replays reached Days 7 and 9 with the correct retained fruit outcomes. Ren’Py resolved all 13,568 dialogue bindings to the accepted Russian text. The 667 lines absent from the earlier routes were drawn separately through their native dialogue nodes. All three previously oversized dialogue lines fit the new dimensions. A targeted replay of `day26.rpy:1167:5` visually confirmed the complete last line. See `work/ru-repair-20261212/report.json`. The replays cover these routes and text surfaces. Other choice combinations and save/load behavior remain untested.

## Native layers for other locales

```sh
mkdir -p work/exports
python3 -B tools/export-native-text.py ~/Downloads/skydivision.app work/script-inventory-v4.json work/native-bindings-v4.json locales/fr work/exports/fr --locale fr
```

The native layer exporter escapes ordinary percent signs at the Ren’Py dialogue boundary and preserves legacy named formatting fields. The displayed French and Chinese wording follows the authored text. The Persian layer sets right-aligned ADV and NVL dialogue and enables right-to-left rendering while Persian is active. The other locale layers use the same shared dialogue window in the repaired app. Locale-specific fonts for the multilingual QA run come from the local test environment.

The post-fix suite in `work/qa-all-fixed-20261212/report.json` records 29 completed Day 30 routes and separate Day 6 regression replays. Every route retained the replacement fruit in the Day 8 regression. The suite verified all 13,568 dialogue bindings per locale and rendered the dialogue outside each recorded route separately. The ten previous percent failures and 44 dialogue overflow measurements cleared. Real menu layout checks also fit the previously flagged Hindi, Thai and Ukrainian choice groups. A German capture shows the full six-line sample. A Persian capture shows both lines sharing a right edge with their numeric groups intact. All 1,225 original image files matched the repaired app byte for byte.

## Source and Russian text

The owner directed translation first and font verification after the text stage on December 11, 2026. The static probe records the original font coverage. The first CLI pass was text-only.

- `tools/inventory.py` scans the 44 authored source files, records non-text code in per-file protected skeleton digests and pins 58 bundled framework scripts. It separates 14,340 visible occurrences from 2,389 protected quoted values. The 72 framework-only fallbacks are from the current engine scripts, since the Spanish framework catalogue has no entry under those keys. Gameplay narrative is directly from Spanish.
- `tools/native-bindings.py` reads inert compiled AST records without importing the engine. The final mapping contains 13,568 unique native dialogue/narration IDs with matching wording and speaker data and checks all 226 choice captions against the compiled menus. This comparison caught 102 quoted animation resource names that are now protected.
- `data/special-scenes.json` binds the state echoes, player name, identity and child-label cases, resource choices and Patreon artwork to source IDs. OCR triage covered 1,225 stills, then all 86 candidates at higher accuracy, and 312 samples from all 23 videos. The two foreground promo assets share three phrases. Classroom board marks are decorative; the media scan does not certify in-game readability or exclude transient text between the sampled frames.
- `locales/ru/001-opening-and-shared-scenes.json` through `119-engine-renderer-and-console.json` hold all 14,340 visible translated occurrences, including all game and engine UI. `locales/ru/display-mappings.json` holds the two Russian hit/miss labels and Russian promo wording. The 348 prologue rows and every authored script row from Day 2 through Day 30 are present. All 182 patron display names retain exact source spelling and spacing, with only the rank label translated. The original stores both Days 24 and 25 in `day24.rpy` with the Day 25 heading at line 2439. The draft also includes the shared result echoes and 41 foraging choices. The `!t` route names the same underlying result variable and localizes only the display value. Branch keys and rewards remain protected.
- Draft terms used beyond the approved glossary include «астратарус» for the cavalry commander, «Шексаду» in the song of the abandoned sheera, «узза» for the fruit and its drink, «гон» for the kergha mating cycle, «нудлуус» for the blue-shelled sea creature, and «митирл» for the named mineral (including its recurrence in Day 21).
- Source continuity observations for review: `day26.rpy:2463` assigns the line to Angel (Red 2), although the spoken instruction also addresses Red 2. `day27.rpy:1499` assigns Li Wei’s simulator response to the Lydia character code. In `day29.rpy:593` and `:596`, the character code is `d` in an exchange whose context points to Sam. The draft preserves these authored bindings and source references. The escort on Day 30 names the same person as Kaelius at line 59 and Kealius at line 221. The proposed Russian wording follows the first spelling, «Каэлиус».
- Run `python3 -B tools/inventory.py ~/Downloads/skydivision.app work/script-inventory-v4.json` to reconstruct the inventory, or add `--verify` to compare it with an existing copy. Expected SHA-256 `cb9bc08acdb030f0f87bf8de1850344d4ae0d0d9d213834b8f87a3362c4a1a03`. Run `python3 -B tools/native-bindings.py ~/Downloads/skydivision.app work/script-inventory-v4.json work/native-bindings-v4.json` for a new binding export. Expected SHA-256 `4c3cbd0b9613076b0f9cf6676b9a36385817fd3c1a6e6ac87266fb5fa14be480`. Verify the completed draft with `python3 -B tools/check-text.py work/script-inventory-v4.json locales/ru --complete`.

## Editorial review

The semantic pass covered all 14,340 script occurrences across 119 batches and all five authored display mappings. The receipts in `data/editorial/` retain exact reviewed IDs and first-draft hashes. The pass proposed 457 corrections. Adjudication revised 11 of those proposals and added two linked corrections, for 459 changed positions in the first independent-review candidate. `data/editorial/decisions-01.json` records the adjudication.

`data/editorial/closure-01.json` pins the 2,177 review positions and the component hashes. The closure includes same-block neighbors, exact repetitions, terminology and referent dependencies, sibling menu choices, shared lookup keys, the mandatory regressions, and separate source statements and protected context. Two runs produced byte-identical files. `data/editorial/independent-01.json` records the completed independent review of candidate `b5db717fbfe68a259acf0c010e3bfd9e8560b7710dcb96149bbe40ca95f23c36`.

The accepted text in `locales/ru` incorporates all 41 independent findings. `data/editorial/decisions-02.json` records the adjudication. `data/editorial/closure-02.json` pins the exact 76-position follow-up, formed from corrected, newly dependent, and explicitly invalidated positions. `data/editorial/independent-02.json` records the clean delta on corpus digest `5ddf1703c519c080377a27ba7965bb527fef3ff4e5bc48fe3f11b0a97e321c28`. Two independent static exports of its native files matched byte for byte. The native manifest digest is `f932aff94076fbbcddaf1f923c8d7f8beac63ec72216afe72c9cf30e4f91927c`. `data/editorial/first-draft-reverse.json` restores the exact authored first draft for reproducing both reviews.

Run these text-only commands from the project root. Each output named by a command must be new. Use a new audit output directory if the existing directories already hold review evidence.

```sh
python3 -B tools/check-review-progress.py work/script-inventory-v4.json work/native-bindings-v4.json
mkdir -p work/editorial-pass-01
python3 -B tools/prepare-editorial.py work/script-inventory-v4.json work/native-bindings-v4.json work/editorial-pass-01/accepted
python3 -B tools/freeze-editorial.py ~/Downloads/skydivision.app work/script-inventory-v4.json work/native-bindings-v4.json work/editorial-pass-01/accepted work/editorial-pass-01/closure
mkdir -p work/editorial-pass-02
python3 -B tools/prepare-editorial.py work/script-inventory-v4.json work/native-bindings-v4.json work/editorial-pass-02/accepted --include-independent
python3 -B tools/freeze-editorial.py ~/Downloads/skydivision.app work/script-inventory-v4.json work/native-bindings-v4.json work/editorial-pass-02/accepted work/editorial-pass-02/closure --previous work/editorial-pass-01/accepted/ru work/editorial-pass-01/closure
python3 -B tools/export-native-text.py ~/Downloads/skydivision.app work/script-inventory-v4.json work/native-bindings-v4.json work/editorial-pass-02/accepted work/editorial-pass-02/native-with-activation
python3 -B tools/write-activation-patch.py ~/Downloads/skydivision.app work/editorial-pass-02/native-with-activation work/editorial-pass-02/activate-ru.patch
```

The static native export has 13,568 dialogue bindings and 685 unique lookup keys for 774 uses, including the two hunt-result display strings. The exporter preserved the authored `d 8` speaker attribute. Static source comparison confirmed preservation of the branch comparisons, player-input normalization, and existing language actions. The output's `activation.json` carries exact source edits for the «Русский» action and localized default player name, 25 font styles for `ruso`, the legacy scaffold file list and the artwork wording. The original blank-name fallback occurs after two visible substitutions. The text adaptation preserves this ordering. The runtime, visual and localized texture gates remain open.

The activation patch SHA-256 is `6a0c2a72baf4f7f8d95a31f52ab2da34dfef890106f4de4e637fd652434af0f7`. The generator verifies all native-export files against the manifest accepted in the independent audit and both base scripts against their original hashes. `git apply --check` passed against the read-only game directory. The in-memory application and reversal matched the accepted edited and original bytes.

For a multilingual build, generate the shared name-entry patch from the original game scripts and the exact native layers included in the build. Use the main native layer as the second argument and add one `--layer` flag per additional native layer. The patch binds the input prompt, default name, and later blank-name fallback to the active locale's string table at their existing script positions.

```sh
python3 -B tools/write-activation-patch.py ~/Downloads/skydivision.app path/to/first-native-layer path/to/player-input.patch --player-input work/script-inventory-v4.json --layer path/to/another-native-layer
```

The Day 23 office-door narration triggered a second static asset inspection. The artwork has no readable name or rank, and its small keypad display remains unresolved at source-pixel scale. The translated narration carries the nameplate reference. See `data/editorial/asset-samdoor.json` for the scene binding, source hash and inspected crop.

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

### Static coverage of the complete Russian draft

Corpus digest `941725a6fbfe3f0f1b44bb78a3f87337e2c6427e5b68e09f1b0e2fbeb3feac8d` covers the first draft and its display mappings in file-name order. The corrected candidate has the same code-point counts and coverage results shown below. Run `python3 -B tools/check-font-coverage.py ~/Downloads/skydivision.app work/script-inventory-v4.json work/editorial-pass-02/accepted/ru` for the candidate. The check uses Fontconfig to read the font character maps and excludes Ren’Py controls and unresolved dynamic input.

| Bundled face | Draft code points | Result |
| --- | --- | --- |
| FuturaRener Regular | 83 / 152 | Existing dialogue and interface face has no Russian alphabet coverage. |
| DejaVu Sans Book | 152 / 152 | Candidate for Russian dialogue, speaker labels, interface, and result display. |
| DejaVu Sans Bold | 152 / 152 | Covers the draft where a bold face is needed. |
| OpenDyslexic3 Regular | 145 / 152 | Missing the combining acute accent, numero sign, and five interface symbols. Accessibility surfaces require a fallback for these code points. |

The count includes 141 dialogue and name characters, 113 authored interface characters, 124 engine interface characters, 11 hunt-result characters, and 32 promo lettering characters. Some characters occur in multiple surfaces. The check measures glyph availability. Wrapping, clipping, dynamic name input, and native language switching remain untested.

The bundled OpenDyslexic transform deliberately excludes Cyrillic from its own range and falls back to the input style face for uncovered code points. The Russian style export supplies DejaVu Sans on that path. Both facts come from static inspection of `renpy/common/00accessibility.rpy` and the exported font rules.

## Process binding

Use the shared stage IDs in SiteForMods `tools/codex-skills/shared/ROUTING.md` (`75fac761503c8cfdeee6281629fa158ce6661f8acaf02e225cee4a66861aa093`), `CHECKPOINT.md` (`fdb88111908321723457532f3e282ac71af8748723db955d6fd21cc3c6ea4712`) and `EARLY-PROBE.md` (`834ea4fe965447f00c59680d149fc1445fe08b8f042f30c99a0504354c9bc237`). The local instruction documents are `~/.codex/instructions/game-localization-prompt.md` (`d32a7f54b3a0634fb31b1c510249eb219e101076cd41cef140636b435e3bae4e`) and `game-localization-audit-workflow.md` (`3fa62673e36744beab611c70ae3720ccbfc15ce39e7443db7cd97dbfeaa9a129`).

The `scope` stage confirms the local read-only source bundle, the target language and the reviewed glossary. The `probe` stage uses static script inspection and local font coverage. CLI localization is text-only. No instance of the game, engine, installer or runtime may be run in this workflow. The eventual corpus, ID mapping, full preserve-exactly set, special-scene registry, adaptation recipe and checks are pinned under the source and translation paths above. Use `./vnrevival glossary work sky-division ru` and `./vnrevival glossary check` in the master checkout for the `glossary` stage. Follow the universal semantic and independent-diff protocol at `editorial`. The `resources`, `package`, `runtime`, `screenshot-upload`, `screenshot-review` and `delivery` gates are tracked separately. Production game publication, visibility, deployment and mod upload are outside this task.

The coordinator and independent reviewer used GPT-6.2 Sol (medium). The review reports bind the reviewer to both audit cycles. The later local runtime check is recorded above.

A bounded byte-preserving text round trip decoded and re-encoded one quoted UTF-8 field per surface in memory and compared the complete source file afterward. The untouched source still matches the hashes above. Cases: dialogue `script.rpy:2174`, choice `script.rpy:2139` and language menu `screens.rpy:312`. The dialogue speaker code can abut the opening quote, so a future extractor must accept that form. This test did not compile, package, run or render a locale.

### Russian-scoped font binding

The bundled parser registers `translate <language> style` as a language-specific style change. The bundled language-change path restores the base style backup, applies the selected language's overrides, and rebuilds styles. The export includes 25 `translate ruso style` bindings derived from the authored font roles, including `default`, `say_label`, `say_dialogue`, `choice_button_text`, `button_text`, `input`, and `input_prompt`. The «Русский» menu entry uses the bundled DejaVu Sans on the existing language-selection screen. Layout and actual language switching remain untested.

Engine source anchors: `renpy/parser.py` SHA-256 `6907224da10020b55a9da73263d85c4201b22249c27996352db8c860be9db7ab`; `renpy/translation/__init__.py` SHA-256 `607efc17123977ecaf7746e89a6ee4c2a8d9381574861d183327aff5690943c0`. The source files were read from the original bundle. No game, engine, or installer executed.
