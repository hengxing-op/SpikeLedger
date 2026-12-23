"""Optional Tk launcher. Review pages themselves only need a browser."""

import webbrowser
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path
from tkinter import BooleanVar, StringVar, Tk, filedialog, messagebox, ttk

from .cli import parser, run_with_messages


def launch():
    app = Tk()
    app.title("SpikeLedger")
    app.geometry("720x590")
    app.minsize(660, 570)
    root = ttk.Frame(app, padding=24)
    root.pack(fill="both", expand=True)
    chinese = False
    captions = []

    def tr(en, zh):
        return zh if chinese else en

    def caption(en, zh):
        text = StringVar(app, value=tr(en, zh))
        captions.append((text, en, zh))
        return text

    heading = ttk.Frame(root)
    heading.pack(fill="x")
    ttk.Label(
        heading, text="SpikeLedger", font=("Segoe UI", 21, "bold"), foreground="#08695f"
    ).pack(side="left")
    ttk.Label(root, textvariable=caption("Local SEEG research tool", "本地 SEEG 科研工具")).pack(
        anchor="w", pady=(1, 15)
    )
    tabs = ttk.Notebook(root)
    tabs.pack(fill="both", expand=True)
    form = ttk.Frame(tabs, padding=16)
    back = ttk.Frame(tabs, padding=16)
    tabs.add(form, text=" Detect ")
    tabs.add(back, text=" Merge ")
    pool = ThreadPoolExecutor(max_workers=1)
    status = StringVar(app)
    active = False
    status_text = ("Choose a recording or start with the synthetic demo.", "请选择记录或合成示例。")
    status.set(tr(*status_text))

    def set_status(en, zh):
        nonlocal status_text
        status_text = (en, zh)
        status.set(tr(*status_text))

    def switch_language():
        nonlocal chinese
        chinese = not chinese
        for text, en, zh in captions:
            text.set(tr(en, zh))
        tabs.tab(form, text=tr(" Detect ", " 检测 "))
        tabs.tab(back, text=tr(" Merge ", " 汇总复核 "))
        status.set(tr(*status_text))

    ttk.Button(heading, textvariable=caption("中文", "English"), command=switch_language).pack(
        side="right"
    )

    def field(parent, row, en, zh, kind=None):
        var = StringVar()
        ttk.Label(parent, textvariable=caption(en, zh)).grid(row=row, column=0, sticky="w", pady=6)
        parent.columnconfigure(1, weight=1)
        ttk.Entry(parent, textvariable=var).grid(row=row, column=1, sticky="ew", padx=8)
        if kind:

            def browse():
                if kind == "folder":
                    choice = filedialog.askdirectory(
                        parent=app, title=tr("Run folder", "原复核目录")
                    )
                elif kind == "many":
                    paths = filedialog.askopenfilenames(
                        parent=app,
                        title=tr("Select receipts", "选择复核回执"),
                        filetypes=[(tr("Receipts", "复核回执"), "*.csv")],
                    )
                    choice = "|".join(paths)
                else:
                    choice = filedialog.askopenfilename(
                        parent=app,
                        title=tr(en, zh),
                        filetypes=[(tr("Local file", "本地文件"), kind)],
                    )
                if choice:
                    var.set(choice)

            ttk.Button(parent, text="…", width=4, command=browse).grid(row=row, column=2)
        return var

    source = field(form, 0, "Recording", "记录", "*.edf *.csv")
    channels = field(form, 1, "EDF contacts (A1,A2)", "EDF 触点 (A1,A2)")
    rate = field(form, 2, "CSV sampling rate (Hz)", "CSV 采样率 (Hz)")
    targets = field(form, 3, "Review targets (optional)", "限定复核触点（可选）")
    peaks = field(form, 4, "External peaks (optional)", "外部候选（可选）", "*.csv")
    cnn = field(form, 5, "AiED model (optional)", "AiED 模型（可选）", "*.pt")
    start = field(form, 6, "First sample (zero-based)", "起点（从 0 起）")
    stop = field(form, 7, "Stop sample (exclusive)", "终点（不含）")
    ttk.Label(
        form,
        textvariable=caption("Uses the original recording reference.", "默认沿用输入参考。"),
        foreground="#536772",
    ).grid(row=8, columnspan=3, sticky="w", pady=8)
    project = field(back, 0, "Run folder", "原复核目录", "folder")
    receipts = field(back, 1, "Receipt CSVs", "复核回执", "many")
    partial = BooleanVar()
    ttk.Checkbutton(
        back, textvariable=caption("Allow pending events", "保留未完成事件"), variable=partial
    ).grid(row=2, columnspan=3, pady=12, sticky="w")
    ttk.Label(
        back, textvariable=caption("Select one receipt per page.", "每页选择一份回执。")
    ).grid(row=3, columnspan=3, sticky="w")

    def run(mode):
        nonlocal active
        if active:
            return
        if mode == "detect":
            if not source.get():
                messagebox.showinfo("SpikeLedger", tr("Choose a recording.", "请选择记录。"))
                return
            args = ["detect", source.get()]
            for k, v in [
                ("--channels", channels),
                ("--fs", rate),
                ("--start", start),
                ("--stop", stop),
                ("--targets", targets),
                ("--peaks", peaks),
                ("--cnn", cnn),
            ]:
                if v.get().strip():
                    args.extend([k, v.get().strip()])
        elif mode == "merge":
            if not (project.get() and receipts.get()):
                messagebox.showinfo(
                    "SpikeLedger", tr("Select a run and receipts.", "请选择复核目录及回执。")
                )
                return
            args = ["merge", project.get(), *receipts.get().split("|")]
            if partial.get():
                args.append("--partial")
        else:
            args = ["demo"]
        folder = filedialog.askdirectory(
            parent=app, title=tr("Choose an output folder", "选择存放新结果的文件夹")
        )
        if not folder:
            return
        dest = Path(folder) / datetime.now().strftime("SpikeLedger-" + mode + "-%Y%m%d-%H%M%S")
        try:
            opts = parser().parse_args([*args, "-o", str(dest)])
        except SystemExit:
            messagebox.showerror("SpikeLedger", tr("Check input arguments.", "请检查输入参数。"))
            return
        active = True
        set_status("Working locally…", "正在本地处理…")
        future = pool.submit(run_with_messages, opts)

        def poll():
            nonlocal active
            if not future.done():
                app.after(200, poll)
                return
            active = False
            try:
                set_status(*future.result())
                first = dest / "review-001.html"
                if first.exists():
                    webbrowser.open(first.as_uri())
                messagebox.showinfo("SpikeLedger", status.get() + "\n\n" + str(dest))
            except Exception as error:
                set_status("Stopped", "已停止")
                messagebox.showerror("SpikeLedger", str(error))

        poll()

    bar = ttk.Frame(root)
    bar.pack(fill="x", pady=10)
    ttk.Button(
        bar, textvariable=caption("Synthetic demo", "合成示例"), command=lambda: run("demo")
    ).pack(side="left")
    ttk.Button(
        bar,
        textvariable=caption("Run", "开始"),
        command=lambda: run("merge" if tabs.index("current") == 1 else "detect"),
    ).pack(side="right")
    ttk.Label(root, textvariable=status, wraplength=550).pack(anchor="w")

    def close():
        if active:
            messagebox.showinfo("SpikeLedger", tr("A task is running.", "正在处理，请稍候。"))
            return
        pool.shutdown()
        app.destroy()

    app.protocol("WM_DELETE_WINDOW", close)
    app.mainloop()
