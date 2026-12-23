# Data handling and trust

Clinical signals can identify people even when headers are absent. Treat **all outputs derived from patient recordings** as restricted. The HTML contains waveform samples. The source map includes original channel labels and a content digest. CSV files can contain timing and contact identifiers. File hashes are identifiers, not anonymization or proof of origin.

Keep the analyst's manifest, source map and candidate table in private storage. Share only the necessary review pages with authorized reviewers. Pages include waveform samples, contact IDs, sample numbers, event IDs, display settings and integrity checks. Limiting the editing scope leaves the other selected channels visible. Select only the channels the reviewer may see.

Use authorized storage, an approved transfer method and an up-to-date browser. Verify the file source before opening HTML. The page checks its embedded data and makes no network requests. A person able to replace the page and its checks could also replace that verification code. The reviewer is responsible for checking that exported progress was saved.

Use current supported dependencies. Load the optional AiED checkpoint only from its documented upstream source. The loader checks exact file size and SHA-256 before inspecting its legacy records and uses restricted PyTorch loading. Never disable those checks for another file.

Report problems privately to the repository maintainers. Share a synthetic reproducer. Omit credentials, recordings, clinical metadata, real file names, unredacted logs and private links.
