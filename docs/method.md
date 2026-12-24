# Signals, proposals and review decisions

[Quick start](../README.md) · [Verification](verification.md)

## Try both input paths

From an installed checkout, create a new directory of simulated signals. The generator also supplies six illustrative peak estimates in two events. The estimates are independent of the detector.

```sh
python examples/make_inputs.py example-input
spikeledger detect example-input/traces.csv --fs 1000 -o template-run
spikeledger detect example-input/traces.csv --fs 1000 --peaks example-input/peaks.csv --targets A1,A2 -o import-run
```

In the imported example, A3 and A4 remain visible for context. Only A1 and A2 can enter the confirmed table. The list of review targets does not imply a seizure onset zone.

## Input contract

Use a single continuous recording with at least two seconds of finite voltages in the selected interval. Select 1–256 contacts at one integer sample rate of 200–20,000 Hz. Contact IDs use one to six Latin letters followed by one to four digits. Use simple uppercase IDs such as A1 and B12. No personal identifiers belong in the channel names.

| Input | Required layout |
| --- | --- |
| CSV | UTF-8 with a header of unique SEEG contact IDs, one time sample per subsequent row, values in µV. No timestamps, comments, blank rows or scalp channels. Specify `--fs`. |
| EDF | Continuous monopolar depth signals with the verified channel layout below and `--channels`. The reader converts declared V, mV or µV to µV. It rejects discontinuous EDF+D. |
| External peaks | UTF-8 CSV with the exact header `channel,sample` or `channel,sample,stage`. Supply uppercase IDs from the selected channels and original integer samples. Duplicate channel/sample pairs and out-of-window rows stop the import. |

For EDF, verify depth contacts and the cardiac boundary against the acquisition system before running. Only recordings with a pre-cardiac intracranial roster are supported. The reader searches header labels for a marker in priority order `EKG`, `ECG`, `ECGL`, `ECGR`, `HEART`, taking the first occurrence for the selected marker. It restricts to preceding channels **before** normalizing labels. Each requested canonical ID must resolve to exactly one index. A later scalp C3 cannot substitute for depth C3. Check the raw index crosswalk in `source-map.json`. A header alone cannot certify channel roles. For incompatible layouts, first export a verified SEEG-only CSV. Keep the mapping and original reference privately.

All samples count from zero in the source file. `--start` includes its sample and `--stop` excludes its sample. Both use the source rate. For example, sample 7300 at 1000 Hz remains 7300 (7.3 s) when reading samples 5000–10999. The selected signal and filtered copies must fit in RAM. Full-file hashing still reads the complete file twice. Choose a bounded interval for large recordings. Truncation changes filter edges and the background scale. There is no automatic deduplication across overlapping runs.

External peaks bypass detection, filtering, CNN scoring and re-referencing. Only explicitly tagged imports include a `stage` column in the analyst's local candidates and event tables. The optional label accepts `W`, `N1`, `N2`, `N3`, `REM`, `pre`, `post`, `ictal` or `unknown`. The event table records `mixed` if labels disagree. Labels never filter events or enter new review pages. Keep earlier receipts paired with their original run folders.

## Detection

1. Keep the input reference by default. `--reference average` subtracts the instantaneous mean of selected contacts. This can introduce apparent synchronous peaks elsewhere. Record the acquisition reference separately.
2. Apply a second-order 1 Hz Butterworth high-pass filter forward and backward. Resample each trace to 200 Hz by polyphase filtering. This is an offline procedure.
3. Use a triangular template adapted from [AiED](../src/spikeledger/THIRD_PARTY.txt). Normalize absolute centered filter responses by the square root of the median one-second response variance. A negligible scale produces no proposals. Use a default threshold of 8 and minimum separation of 13 samples at 200 Hz. Adjust the threshold with `--threshold`. The score is a screening statistic.
4. Map each coarse estimate back to the native grid. Within −15 to +5 ms, select the largest absolute excursion relative to the mean from −160 to −110 ms, falling back to the search-window median if necessary. The review page uses the native-rate filtered signal. Both sample positions remain in `candidates.csv`.
5. Sort retained peaks by refined time. Start a new event when a contact repeats or when a peak exceeds the span from the first peak. The default span is 30 ms, adjustable from 0 to 100 ms with `--group-ms`. A group is a review unit. Coincidence can arise from common fields, the reference or unrelated activity.

## Optional AiED scoring

The base package works without a CNN. The [Windows edition](../portable/NOTICES.txt) includes the original model and enables CPU scoring by default. Uncheck the CNN option for template-only detection. External peaks bypass the CNN.

The source archive and Python wheel omit the weights. To use the optional CPU scorer from a source checkout, install the extra and obtain the original [model_aied.pt from ecoglab/aied](https://github.com/ecoglab/aied/blob/cfa17cc656bc2b12214285d26aaa53488bbc72de/model_aied.pt) under the applicable terms. Store it separately. SpikeLedger never retrieves it.

```sh
python -m pip install ".[cnn]"
spikeledger detect example-input/traces.csv --fs 1000 --cnn /path/to/model_aied.pt -o scored-run
```

The loader checks the exact size (44,803,244 bytes) and SHA-256 before parsing.

```text
b60dd6555a756f72e9a83e7e05ae76dd935a7997f1bbcc425ba2340bbff6419c
```

The pinned legacy file uses historical PyTorch module records. The adapter rewrites those records in memory, allows only the required classes during restricted loading and transfers the state strictly to a two-class ResNet-18. Use a compatible PyTorch and torchvision pair. Never bypass the file check or enable unrestricted pickle loading.

The scorer applies a 50 Hz notch to the 200 Hz trace. It renders a two-second spectrogram centered 12 samples at 200 Hz before the coarse estimate, matching the legacy scoring convention. Its class-0 softmax value is stored in `cnn`. With scoring enabled, values below 0.5 remain in the candidates table with `keep=False` and do not appear on review pages. Border windows without a complete spectrogram remain reviewable with a blank score. The 50 Hz assumption may not fit other recording environments. These scores are uncalibrated for new populations. Reproducing every historical preprocessing and classification result is outside this implementation.

## Review and merge

Each page contains up to 80 events by default. Set `--batch-size` between 1 and 500. Pages also split at a 24 MB encoded waveform budget. No pages are produced if nothing is retained. Keep the complete original run together. Share only the necessary HTML files with authorized reviewers.

- Each clip extends up to 300 ms before and 400 ms after the first suggestion. Adjust the pre- and post-peak views separately in 50 ms steps. The display baseline is the mean voltage from −150 to −50 ms relative to the anchor, using the clip mean if the interval is incomplete. Amplitude labels show absolute deviations from that baseline. The cursor reports the original sample number and displayed voltage.
- Up to nine channels share one scale per view. Scroll the wheel to move through the roster. Hold Space over the plot and use the wheel to adjust gain. The percent button resets gain. Zoom can clip the visible trace. Vertical guides at ±50 and ±100 ms are visual references. Horizontal dotted lines are spaced by 100 µV when space permits.
- A click searches within about ±6 ms for the largest absolute excursion from that contact's clip mean. Shift-click uses the indicated sample. Right-click suppresses a suggestion or clears an added peak. Each edit returns the event to pending.
- Accepting an event retains all in-scope suggestions except those explicitly removed or replaced. At least one in-scope peak is required. Targets restrict editing and acceptance while retaining the full set of events and context. Rejected, uncertain and pending rows have no confirmed peaks.
- The CSV receipt records packet and event IDs, decision, final overrides, ordered contacts and samples. For example, `A2:1725|A4:x` moves A2 and removes A4. Equal-time suggestions keep input order. The receipt records the resulting edits, not every mouse action. Export before closing. Keep the CSV unchanged by spreadsheet programs.
- Merge checks the original files and recomputes the ordered result from the edits. Use one receipt per packet. The default requires all decisions. `--partial` records missing pages and unfinished decisions as pending.

`events.csv` gives event-level decisions. `audit.csv` distinguishes original, manually placed, removed and unreviewed peaks. `confirmed.csv` lists only accepted peaks, one row per contact per event, in time order. Seconds use the source clock. Equal times cannot establish a physiological order. For handling real data, read the [security notes](../SECURITY.md).
