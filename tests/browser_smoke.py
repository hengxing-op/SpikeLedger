"""Optional, explicit browser test. Run with pytest tests/browser_smoke.py."""

import csv
import os
from pathlib import Path

import numpy as np
from playwright.sync_api import expect, sync_playwright

from spikeledger.packets import build
from spikeledger.receipts import merge
from spikeledger.recording import Recording

DEMO = Path(__file__).resolve().parents[1] / "examples" / "demo"


def export(page, path):
    with page.expect_download() as info:
        page.locator("#save").click()
    info.value.save_as(path)


def test_local_review_roundtrip(tmp_path):
    partial = tmp_path / "first.csv"
    final = tmp_path / "completed.csv"
    requests = []
    errors = []
    with sync_playwright() as driver:
        browser = driver.chromium.launch(channel=os.getenv("SPIKELEDGER_BROWSER"))
        try:
            page = browser.new_page(
                offline=True, locale="en-US", viewport={"width": 1370, "height": 824}
            )
            page.set_default_timeout(7000)
            page.on("pageerror", lambda exc: errors.append(str(exc)))
            page.on("request", lambda req: requests.append(req.url))
            page.goto((DEMO / "review-001.html").as_uri())
            expect(page.locator("html")).to_have_attribute("lang", "en")
            expect(page.locator("#lang")).to_have_text("中文")
            expect(page.locator("#progressText")).to_have_text("0 / 12")
            expect(page.locator("#traces svg")).to_be_visible()
            expect(page.locator("#meta")).not_to_contain_text("Unstaged")
            expect(page.locator("#foot")).to_have_text("Research only")
            expect(page.locator('#traces circle[fill="#2ca02c"]')).to_have_count(4)
            position = page.evaluate("() => ({x:geometry.pad+geometry.wide*.58,y:geometry.dy*1.5})")
            trace = page.locator("#traces")
            trace.click(position=position, modifiers=["Shift"])
            expect(page.locator("#chips .changed")).to_contain_text("A2")
            expect(page.locator('#traces circle[fill="#2ca02c"]')).to_have_count(4)
            expect(page.locator('#traces circle[fill="#d62728"]')).to_have_count(1)
            page.locator("#lang").click()
            expect(page.locator("#chips .changed")).to_contain_text("A2")
            page.locator("#lang").click()
            expect(page.locator("html")).to_have_attribute("lang", "en")
            page.locator("#undo").click()
            expect(page.locator("#chips .changed")).to_have_count(0)
            trace.click(position=position, modifiers=["Shift"])
            for key in ("1", "2", "3"):
                page.keyboard.press(key)
            export(page, partial)
            page.reload()
            expect(page.locator("#progressText")).to_have_text("0 / 12")
            page.locator("#file").set_input_files(partial)
            expect(page.locator("#progressText")).to_have_text("3 / 12")
            expect(page.locator("#title")).to_contain_text("Event 04")
            page.locator("#lang").click()
            expect(page.locator("html")).to_have_attribute("lang", "zh-CN")
            expect(page.locator("#foot")).to_have_text("仅供科研")
            for _ in range(9):
                page.keyboard.press("1")
            expect(page.locator("#progressText")).to_have_text("12 / 12")
            export(page, final)
        finally:
            browser.close()
    assert not errors
    assert all(url.startswith(("file:", "blob:")) for url in requests)
    assert merge(DEMO, [partial], tmp_path / "draft", partial=True) == (12, 4)
    assert merge(DEMO, [final], tmp_path / "out") == (12, 32)
    with (tmp_path / "out" / "events.csv").open(encoding="utf8", newline="") as src:
        rows = list(csv.DictReader(src))
    assert [r["status"] for r in rows[:3]] == ["accepted", "rejected", "uncertain"]
    assert rows[0]["sequence"] == "A1>A3>A4>A2"
    samples = [int(s) for s in rows[0]["samples"].split("|")]
    assert samples[:3] == [1693, 1711, 1716]
    assert abs(samples[3] - 1725) <= 1


def test_channel_navigation_and_native_samples(tmp_path):
    # The target is initially below the first nine channels. The earlier
    # suggestion is visible for context and must not be adjudicated.
    names = [f"A{i}" for i in range(1, 17)]
    data = np.zeros((16, 4000))
    data[11, 2010] = -80.0
    data[11, 2030] = -60.0
    peaks = tmp_path / "input.csv"
    peaks.write_text("channel,sample,stage\nA11,2000,N2\nA12,2010,N2\n")
    run = tmp_path / "run"
    build(
        Recording(data, 1000, names, "example", {"role": "synthetic"}),
        run,
        peaks=peaks,
        targets=["A12"],
    )
    receipt = tmp_path / "return.csv"
    with sync_playwright() as driver:
        browser = driver.chromium.launch(channel=os.getenv("SPIKELEDGER_BROWSER"))
        try:
            page = browser.new_page(
                offline=True, locale="zh-CN", viewport={"width": 1200, "height": 680}
            )
            page.set_default_timeout(6000)
            page.goto((run / "review-001.html").as_uri())
            expect(page.locator("#range")).to_contain_text("8–16 / 16")
            expect(page.locator("html")).to_have_attribute("lang", "en")
            expect(page.locator("#save")).to_have_text("Export CSV")
            page.locator("#lang").click()
            expect(page.locator("#save")).to_have_text("导出标注 CSV")
            page.reload()
            expect(page.locator("#save")).to_have_text("Export CSV")
            page.locator("#lang").click()
            expect(page.locator("#meta")).not_to_contain_text("N2")
            expect(page.locator("#traces")).to_contain_text("幅值 80 µV")
            page.locator("#up").click()
            expect(page.locator("#range")).to_contain_text("7–15 / 16")
            page.locator("#return").click()
            expect(page.locator("#range")).to_contain_text("8–16 / 16")
            page.locator("#before").fill("0.1")
            page.locator("#before").press("Tab")
            page.locator("#after").fill("0.3")
            page.locator("#after").press("Tab")
            page.locator("#bigger").click()
            expect(page.locator("#gain")).to_have_text("125%")
            page.locator("#gain").click()
            trace = page.locator("#traces")
            trace.hover()
            page.mouse.wheel(0, -100)
            expect(page.locator("#range")).to_contain_text("7–15 / 16")
            for row in (4, 5):
                xy = page.evaluate(
                    "(row)=>({x:geometry.pad+geometry.wide*.325,y:geometry.dy*(row+.5)})", row
                )
                trace.click(position=xy, modifiers=["Shift"])
                if row == 4:
                    expect(page.locator("#msg")).to_contain_text("仅作参考")
                    expect(page.locator("#chips .changed")).to_have_count(0)
            expect(page.locator("#chips .changed")).to_contain_text("A12")
            page.locator("#accept").click()
            export(page, receipt)
        finally:
            browser.close()
    assert merge(run, [receipt], tmp_path / "result") == (1, 1)
    with (tmp_path / "result" / "confirmed.csv").open(encoding="utf8") as f:
        confirmed = next(csv.DictReader(f))
    assert confirmed["channel"] == "A12" and abs(int(confirmed["sample"]) - 2030) <= 1
