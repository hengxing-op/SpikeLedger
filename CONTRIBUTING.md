# Development

Use an isolated Python environment. Run the following from a clean checkout.

```sh
python -m pip install -e ".[test]"
python -m pytest -q
python -m spikeledger demo -o local-run
```

The CNN test skips unless the optional runtime is installed and the AIED_MODEL environment variable names the pinned local file. No test downloads weights.

For a separate offline browser check, install Playwright in the development environment. This uses the packaged example and a temporary directory. The browser is only a test dependency.

```sh
python -m pip install "playwright>=1.50,<2"
python -m playwright install chromium --only-shell
python -m pytest -q tests/browser_smoke.py
```

To test an existing Chrome or Edge installation instead, skip the browser download and set the SPIKELEDGER_BROWSER environment variable to `chrome` or `msedge`.

Keep fixtures synthetic. Use the generated example to reproduce UI issues. Include expected and observed sample indices, review state and contact scope. Never add a patient recording, real review page, receipt, model binary, local path, or a screenshot of real data to a contribution.

Before changing the receipt schema, test round-trip export, interrupted review, altered input, duplicate receipt, non-monotonic contact order and target-only review. Include a compatibility note for any change that invalidates saved decisions.

The repository lists allowed paths individually in .gitignore. Add an explicit entry when introducing a new project file. Verify the staged file list before committing. Build distributions from a clean source checkout and inspect their contents. Only deterministic synthetic demo files belong under examples/demo. Do not run real data in that directory.
