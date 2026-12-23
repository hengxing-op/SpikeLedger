# SpikeLedger

[中文使用说明](README.zh-CN.md) · [Method and formats](docs/method.md) · [Verification](docs/verification.md)

SpikeLedger turns candidate spikes from stereo-EEG (SEEG) into self-contained review pages. A reviewer can move one peak, keep the other suggestions, and return a CSV. The analyst can recover the original sample, the edit and the final decision for each contact.

**Try it without installing Python.** Download the source archive, extract it and open [examples/demo/review-001.html](examples/demo/review-001.html) in a current desktop browser. The review page and desktop app always open in English. Select **中文** to switch to Chinese for the current window. The example has 12 synthetic events across six contacts.

![SpikeLedger review of a synthetic six-contact event, with suggested peak times and a decision toolbar](docs/preview.png)

**Research use only.** A candidate is a signal selected for review. These tests establish software behavior on simulated data. They do not establish clinical accuracy, independent generators or propagation direction.

## Quick start

Use Python 3.10–3.13 in a fresh environment. Run these commands from the extracted repository. On Linux the optional desktop picker may require the distribution's Tk package.

```sh
python -m pip install .
spikeledger gui
```

On Windows, `Launch-Windows.cmd` opens the same picker when Python and the dependencies are available on PATH. The review HTML has no external runtime dependencies and requires no account. Use only trusted pages. Keep real recordings, pages, source maps and receipts in approved private storage.

## Review your first event

1. Hover over a trace for the contact, voltage and original sample number. The first suggestion sets time zero. Vertical guides mark ±50 and ±100 ms. Adjust the pre- and post-peak windows independently.
2. Suggested peaks are green. Click to move a peak to a nearby extremum. The edit appears in red alongside the original. Shift-click places a peak at the indicated sample. Right-click removes a suggestion. Undo reverses the last edit or decision.
3. Choose **Accept**, **Reject** or **Uncertain** with keys **1**, **2** or **3**. Left and right browse events without deciding. Up and down scroll contacts. With targets specified, gray contacts are context only.
4. Click **Export CSV** before closing. Check the download. To continue, open the same HTML and choose **Resume from CSV** with its CSV. No progress is stored by a server or in browser storage.
5. To merge an unfinished example, replace `my-review.csv` with the downloaded file name. Use the original directory paired with the HTML.

```sh
spikeledger merge examples/demo my-review.csv --partial -o example-results
```

The example receipt belongs to the bundled demo. A fresh run can differ across numerical libraries. Never substitute a newly generated directory for the original.

## Create your own run

These examples use 32 seconds of synthetic signals. Run them from the extracted source directory.

```sh
# Generate new synthetic pages
spikeledger demo -o synthetic-run

# Create a signal CSV and a candidate CSV
python examples/make_inputs.py example-input

# Detect candidates between 10 seconds inclusive and 30 seconds exclusive
spikeledger detect example-input/traces.csv --fs 1000 --start 10000 --stop 30000 -o run-csv

# Import existing peaks in zero-based samples from the original file
spikeledger detect example-input/traces.csv --fs 1000 --peaks example-input/peaks.csv -o run-import
```

For an authorized continuous EDF, substitute your file, verified contact IDs and downloaded receipts. The second command illustrates a two-page run.

```sh
spikeledger detect recording.edf --channels A1,A2,A3,A4 --targets A1,A2 -o run-edf
spikeledger merge run-edf first.csv second.csv -o reviewed
```

The EDF reader requires the documented acquisition layout and explicit contact IDs. It refuses unresolved channel roles, mixed rates and discontinuous EDF+D. For other layouts, export a verified, continuous SEEG-only matrix. The detector works at 200 Hz and refines at the native rate. It keeps the input reference by default. No study annotations or coordinates are required. Optional [AiED scoring](docs/method.md#optional-aied-scoring) runs locally with the original pinned model.

A peak import requires just two columns.

```csv
channel,sample
A1,3500
A3,3511
A2,3518
```

### What comes back

| File | Meaning |
| --- | --- |
| `candidates.csv` | Every proposal, its initial and refined samples, and any CNN decision |
| `review-001.html`, … | Short waveforms and offline controls for each batch |
| `manifest.json`, `source-map.json` | Local matching information. Keep these and the original pages together |
| `events.csv` | One decision per event including pending and negative outcomes |
| `audit.csv` | Suggested, edited and final samples, with provenance |
| `confirmed.csv` | Accepted peaks in review scope with original sample indices and seconds |

Outputs must go to a new directory. The merger checks packet contents, row order, event IDs, scope and the sequence reconstructed from edits. Multiple versions of the same receipt are rejected. A digest detects mismatches. It cannot authenticate a reviewer.

## Development and attribution

See [CONTRIBUTING.md](CONTRIBUTING.md) for tests and [SECURITY.md](SECURITY.md) for data handling. New code is covered by [MIT](LICENSE). The template and optional spectrogram stage adapt ideas from [AiED](https://github.com/ecoglab/aied) by the Dartmouth Epilepsy and Cognition Lab. The [upstream notice](src/spikeledger/THIRD_PARTY.txt) accompanies the package. See [Quon et al. (2021)](https://www.sciencedirect.com/science/article/pii/S1388245721007677) for the original detector. Cite the upstream method separately when using it. No pretrained weights or patient recordings are included.
