"""Tkinter desktop UI for Jufa crawler."""

from __future__ import annotations

import os
import queue
import threading
import traceback
from dataclasses import asdict
from tkinter import BOTH, END, LEFT, RIGHT, VERTICAL, X, Y, filedialog, messagebox, ttk
import tkinter as tk

from .client import CrawlerError, JufaCrawlerClient
from .exporter import export_outcome_to_excel
from .models import CrawlConfig


class TkCrawlerApp:
    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.root.title("Jufa Law Crawler")
        self.root.geometry("980x700")
        self.root.minsize(860, 620)

        self._queue: "queue.Queue[tuple[str, object]]" = queue.Queue()
        self._stop_event = threading.Event()
        self._worker_thread: threading.Thread | None = None

        self._build_widgets()
        self._tick_queue()

    def _build_widgets(self) -> None:
        style = ttk.Style(self.root)
        try:
            style.theme_use("vista")
        except Exception:
            pass

        frame = ttk.Frame(self.root, padding=16)
        frame.pack(fill=BOTH, expand=True)

        title = ttk.Label(frame, text="Jufa Law Crawler", font=("Segoe UI", 18, "bold"))
        title.pack(anchor="w")
        subtitle = ttk.Label(
            frame,
            text="Input account + keyword, choose output folder, then start crawling.",
        )
        subtitle.pack(anchor="w", pady=(0, 10))

        form = ttk.LabelFrame(frame, text="Task Parameters", padding=12)
        form.pack(fill=X)

        self.account_var = tk.StringVar()
        self.password_var = tk.StringVar()
        self.keyword_var = tk.StringVar()
        self.output_dir_var = tk.StringVar(value=os.path.abspath("./output"))
        self.max_pages_var = tk.IntVar(value=0)
        self.interval_var = tk.IntVar(value=500)

        self._add_row(form, 0, "Account", ttk.Entry(form, textvariable=self.account_var, width=32))
        self._add_row(
            form,
            1,
            "Password",
            ttk.Entry(form, textvariable=self.password_var, show="*", width=32),
        )
        self._add_row(form, 2, "Keyword", ttk.Entry(form, textvariable=self.keyword_var, width=64))

        output_entry = ttk.Entry(form, textvariable=self.output_dir_var, width=54)
        browse_btn = ttk.Button(form, text="Browse", command=self._choose_output_dir)
        self._add_row(form, 3, "Output Directory", output_entry, browse_btn)

        max_pages_spin = ttk.Spinbox(form, from_=0, to=100000, textvariable=self.max_pages_var, width=10)
        interval_spin = ttk.Spinbox(form, from_=0, to=60000, textvariable=self.interval_var, width=10)
        self._add_row(form, 4, "Max Pages (0=unlimited)", max_pages_spin)
        self._add_row(form, 5, "Request Interval (ms)", interval_spin)

        control_row = ttk.Frame(frame)
        control_row.pack(fill=X, pady=(10, 6))
        self.start_btn = ttk.Button(control_row, text="Start Crawl", command=self._start_crawl)
        self.stop_btn = ttk.Button(control_row, text="Stop", command=self._stop_crawl, state="disabled")
        self.start_btn.pack(side=LEFT)
        self.stop_btn.pack(side=LEFT, padx=(8, 0))

        self.progress_var = tk.IntVar(value=0)
        self.progress = ttk.Progressbar(frame, maximum=100, variable=self.progress_var)
        self.progress.pack(fill=X, pady=(4, 4))

        self.stats_var = tk.StringVar(
            value="Total: 0 | Collected: 0 | Success: 0 | NoPermission: 0 | ParseFail: 0"
        )
        stats_label = ttk.Label(frame, textvariable=self.stats_var)
        stats_label.pack(anchor="w", pady=(0, 8))

        logs_frame = ttk.LabelFrame(frame, text="Logs", padding=8)
        logs_frame.pack(fill=BOTH, expand=True)
        self.log_text = tk.Text(logs_frame, height=20, wrap="word", font=("Consolas", 10))
        self.log_text.pack(side=LEFT, fill=BOTH, expand=True)
        scroll = ttk.Scrollbar(logs_frame, orient=VERTICAL, command=self.log_text.yview)
        scroll.pack(side=RIGHT, fill=Y)
        self.log_text.configure(yscrollcommand=scroll.set)
        self.log_text.configure(state="disabled")

    def _add_row(self, parent: ttk.LabelFrame, row: int, label: str, widget: tk.Widget, extra: tk.Widget | None = None) -> None:
        ttk.Label(parent, text=label).grid(row=row, column=0, sticky="w", padx=(0, 8), pady=4)
        widget.grid(row=row, column=1, sticky="ew", pady=4)
        if extra is not None:
            extra.grid(row=row, column=2, sticky="w", padx=(8, 0), pady=4)
        parent.grid_columnconfigure(1, weight=1)

    def _choose_output_dir(self) -> None:
        selected = filedialog.askdirectory(initialdir=self.output_dir_var.get() or os.getcwd())
        if selected:
            self.output_dir_var.set(selected)

    def _start_crawl(self) -> None:
        if self._worker_thread and self._worker_thread.is_alive():
            messagebox.showwarning("Running", "Task is already running.")
            return

        account = self.account_var.get().strip()
        password = self.password_var.get().strip()
        keyword = self.keyword_var.get().strip()
        output_dir = self.output_dir_var.get().strip()
        if not account or not password or not keyword or not output_dir:
            messagebox.showwarning("Missing Inputs", "account / password / keyword / output_dir are required.")
            return

        os.makedirs(output_dir, exist_ok=True)
        config = CrawlConfig(
            account=account,
            password=password,
            keyword=keyword,
            output_dir=output_dir,
            max_pages=self.max_pages_var.get() or None,
            request_interval_ms=max(0, self.interval_var.get()),
            enable_browser_fallback=True,
        )

        self.progress_var.set(0)
        self._set_buttons(running=True)
        self._stop_event.clear()
        self._append_log("task started")

        self._worker_thread = threading.Thread(target=self._worker_main, args=(config,), daemon=True)
        self._worker_thread.start()

    def _stop_crawl(self) -> None:
        self._stop_event.set()
        self._append_log("stop requested")

    def _worker_main(self, config: CrawlConfig) -> None:
        try:
            def log_callback(line: str) -> None:
                self._queue.put(("log", line))

            def progress_callback(current: int, total: int) -> None:
                self._queue.put(("progress", (current, total)))

            client = JufaCrawlerClient(
                log_callback=log_callback,
                progress_callback=progress_callback,
                stop_event=self._stop_event,
            )
            outcome = client.run(config)
            output_path = export_outcome_to_excel(outcome, config.output_dir)
            self._queue.put(("done", {"outcome": outcome, "output_path": output_path}))
        except CrawlerError as exc:
            self._queue.put(("error", str(exc)))
        except Exception as exc:  # noqa: BLE001
            self._queue.put(("error", f"{exc}\n{traceback.format_exc()}"))

    def _tick_queue(self) -> None:
        try:
            while True:
                kind, payload = self._queue.get_nowait()
                if kind == "log":
                    self._append_log(str(payload))
                elif kind == "progress":
                    current, total = payload
                    if total > 0:
                        self.progress_var.set(max(0, min(100, int(current * 100 / total))))
                elif kind == "done":
                    self._handle_done(payload)
                elif kind == "error":
                    self._handle_error(str(payload))
        except queue.Empty:
            pass
        self.root.after(100, self._tick_queue)

    def _handle_done(self, payload: dict) -> None:
        outcome = payload["outcome"]
        output_path = payload["output_path"]
        summary = outcome.summary
        self.stats_var.set(
            "Total: {total_hits} | Collected: {collected_metadata} | Success: {success_count} | "
            "NoPermission: {no_permission_count} | ParseFail: {parse_fail_count}".format(
                total_hits=summary.total_hits,
                collected_metadata=summary.collected_metadata,
                success_count=summary.success_count,
                no_permission_count=summary.no_permission_count,
                parse_fail_count=summary.parse_fail_count,
            )
        )
        self._append_log(f"output: {output_path}")
        self._set_buttons(running=False)
        messagebox.showinfo("Task Finished", f"Excel exported:\n{output_path}")

    def _handle_error(self, error: str) -> None:
        self._append_log(f"ERROR: {error}")
        self._set_buttons(running=False)
        messagebox.showerror("Task Failed", error)

    def _set_buttons(self, running: bool) -> None:
        self.start_btn.configure(state="disabled" if running else "normal")
        self.stop_btn.configure(state="normal" if running else "disabled")

    def _append_log(self, text: str) -> None:
        self.log_text.configure(state="normal")
        self.log_text.insert(END, text + "\n")
        self.log_text.see(END)
        self.log_text.configure(state="disabled")


def launch() -> None:
    root = tk.Tk()
    app = TkCrawlerApp(root)
    root.mainloop()
