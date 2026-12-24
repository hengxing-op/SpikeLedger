# Verification for 0.1.0

The inputs for these checks were generated signals, including genuine EDF containers written from arrays. No clinical recording was used. The Windows edition bundles the same AiED checkpoint used in the optional Python test.

## Portable Windows x64 checks

The extracted Windows build passed its launcher self-test and the 82 Python tests on the build PC. The desktop checks used scripted inputs and simulated file dialogs. The detector scored all 37 synthetic proposals and produced 12 review events. Importing the six example peaks bypassed the CNN and yielded two events. A Chrome session in offline mode exercised peak editing, CSV export, resume and a second export. The desktop merger recovered the changed A2 peak and the three unchanged peaks from the first event.

These checks cover one Windows PC. The executable is unsigned. The standard GitHub Actions jobs below exercise the source installation separately.

## Reproduce the checks

Follow [CONTRIBUTING.md](../CONTRIBUTING.md) for installation, the Python suite and the separate Playwright check. For a short manual check, open the [offline example](../examples/demo/review-001.html) after extracting the source archive. Keep the three companion files with it.

1. The page opens in English even when the browser uses Chinese. The first event has four proposals at samples 1693, 1703, 1711 and 1716. The event anchor is 1693.
2. Shift-click A2 about 32 ms after the anchor. The order should change to A1, A3, A4, A2. Undo should restore the original order. Repeat the change.
3. Accept the first event, reject the second and mark the third uncertain. Export, reload and resume with that file. The fourth event should be active and progress should read 3 / 12.
4. Merge with `--partial`. The first event should contribute exactly four peaks. The other nine unfinished events must be pending. A normal merge should refuse that same unfinished receipt.
5. Accept the remaining events for this software check and export again. Merge the complete receipt alone. In `audit.csv`, only A2 in event one should be marked manual. Its three unchanged suggestions should remain accepted. The scripted decisions yield 12 event rows and 32 confirmed contact peaks. These counts are specific to this exercise.

## Release checks

To check a specific revision, open the [GitHub Actions runs](https://github.com/hengxing-op/SpikeLedger/actions/workflows/ci.yml) and match the commit. The workflow runs on Windows and Ubuntu with Python 3.10 and 3.12. It omits the external AiED checkpoint and runs the offline browser tests separately on Ubuntu with Python 3.12.

Version 0.1.0 uses the same detector and review code as 0.1.0rc4. The example keeps the same event IDs and waveforms. The version change gives the review page a new identifier. Keep each receipt with the original directory that produced it.

## Local checks on 0.1.0rc4

| Check | Coverage |
| --- | --- |
| Python 3.12 on Windows, NumPy 1.26.4, SciPy 1.13.1, pyEDFlib 0.1.42 | 82 tests passed including the optional AiED test. |
| Separate Python 3.12 environment, NumPy 2.5.5, SciPy 1.18.1, pyEDFlib 0.1.42 | 81 passed. Only the optional model test skipped. |
| Linux x86-64, Python 3.11, NumPy 2.3.1, SciPy 1.16.0, pyEDFlib 0.1.42 | 81 passed. Only the optional model test skipped. The installed wheel generated the 12-event demo. |
| Windows wheel installation in a fresh environment | Checked dependencies, command entry point, generated pages, CSV detection and import, desktop demo with simulated dialogs, and a completed browser receipt. |
| Desktop launcher on Chinese Windows | Verified that each window starts in English. Switching languages preserved the selected tab, entered values, checkbox and result counts. |
| Disconnected Chrome and Edge on Windows | Two separate Playwright tests passed in each browser using local files. They exercised editing, undo, keyboard decisions, saved progress, language switching, both merges, a 16-channel case, asymmetric time windows and a restricted target. |
| Previous examples | All 37 contact proposals and 12 event identities matched the previous example. Receipts from the three earlier release candidates merged with their own run folders. The current example rejected all three old receipts. |
| Optional CPU scorer with PyTorch 2.7.1 and torchvision 0.22.1 | Compared the legacy and rebuilt network outputs on a fixed tensor. Checked an incomplete window. Scored 37 synthetic proposals through the CSV command. |
| Synthetic timing | Injected signed triangular peaks at 200, 256, 512, 1000, 1024 and 2000 Hz. Checked recovery on the source grid for these fixtures. |
| Identity and integrity | Checked repeated pre-cardiac names, later scalp names, missing boundaries, non-monopolar labels, discontinuity, window offsets, altered packet files, duplicate or unrelated receipts, and restricted contact scope. |

The source checks compare the bundled waveforms with signals regenerated from the demo seed. The browser page receives only the display settings and relevant event data. A separate test verifies that changing a detector setting in the local manifest still invalidates a receipt.

## Limits

- The synthetic example was designed to exercise the controls and time base. It provides no patient-level sensitivity, specificity, accuracy or reader agreement estimate.
- Network compatibility on a test tensor does not establish historical preprocessing equivalence. Different references, thresholds, noise spectra and event windows can change the proposals.
- Review receipts support data consistency checks. They do not identify the reviewer or establish clinical validity. A saved receipt records final choices, not a forensic history.
- Inspect the channel map and a sample of proposed and missed events in an approved research environment before applying a detector to a new acquisition system. Keep source data, review pages and real exports private.
