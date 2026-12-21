"""CustomTkinter dashboard. Heavy work runs in a thread; UI updates come via a queue."""
import queue, threading
import customtkinter as ctk
import psutil
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
from matplotlib.figure import Figure
import benchmark
from shared_engine import SharedEngine, GB

RAM_STEPS = [1, 2, 4, 8, 16, 24]


class App(ctk.CTk):
    def __init__(self):
        super().__init__()
        self.title("PDC Zero-Copy Parallel Processor")
        self.geometry("1150x780")
        self.q, self.busy, self.engine, self.ram = queue.Queue(), False, None, None
        self.times = {}

        top = ctk.CTkFrame(self); top.pack(fill="x", padx=10, pady=8)
        self.ram_label = ctk.CTkLabel(top, text="RAM: 4 GB", width=100); self.ram_label.pack(side="left", padx=8)
        self.slider = ctk.CTkSlider(top, from_=0, to=5, number_of_steps=5,
                                    command=lambda v: self.ram_label.configure(text=f"RAM: {RAM_STEPS[round(v)]} GB"))
        self.slider.set(2); self.slider.pack(side="left")
        ctk.CTkLabel(top, text="Cores").pack(side="left", padx=(20, 5))
        self.cores = ctk.CTkOptionMenu(top, values=[str(c) for c in benchmark.CORES], width=80)
        self.cores.set("4"); self.cores.pack(side="left")
        self.buttons = [ctk.CTkButton(top, text="Run selected", command=lambda: self.start([int(self.cores.get())])),
                        ctk.CTkButton(top, text="Full benchmark", command=lambda: self.start(benchmark.CORES))]
        for b in self.buttons:
            b.pack(side="left", padx=8)

        tele = ctk.CTkFrame(self); tele.pack(fill="x", padx=10)
        self.mem_label = ctk.CTkLabel(tele, text="")
        self.mem_label.grid(row=0, column=0, columnspan=8, pady=4)
        self.mem_bar = ctk.CTkProgressBar(tele, width=900)
        self.mem_bar.grid(row=1, column=0, columnspan=8)
        self.gauges = []
        for i in range(psutil.cpu_count()):
            cell = ctk.CTkFrame(tele, fg_color="transparent")
            cell.grid(row=2 + i // 8, column=i % 8, padx=8, pady=3)
            label = ctk.CTkLabel(cell, text=f"CPU{i}"); label.pack()
            bar = ctk.CTkProgressBar(cell, width=110); bar.pack()
            self.gauges.append((label, bar))
        tele.grid_columnconfigure(tuple(range(8)), weight=1)

        self.progress = ctk.CTkProgressBar(self); self.progress.set(0)
        self.progress.pack(fill="x", padx=10, pady=8)
        self.status = ctk.CTkLabel(self, text=f"Ready. {psutil.cpu_count()} logical cores detected.")
        self.status.pack()
        self.fig = Figure(figsize=(11, 3.2))
        self.canvas = FigureCanvasTkAgg(self.fig, self)
        self.canvas.get_tk_widget().pack(fill="both", expand=True, padx=10, pady=8)

        self.protocol("WM_DELETE_WINDOW", self.on_close)
        self.telemetry()
        self.poll()

    def telemetry(self):
        m = psutil.virtual_memory()
        self.mem_label.configure(text=f"System RAM: {(m.total - m.available)/GB:.1f} / {m.total/GB:.1f} GB ({m.percent}%)")
        self.mem_bar.set(m.percent / 100)
        for i, ((label, bar), v) in enumerate(zip(self.gauges, psutil.cpu_percent(percpu=True))):
            label.configure(text=f"CPU{i}: {v:.0f}%"); bar.set(v / 100)
        self.after(1000, self.telemetry)

    def start(self, core_list):
        self.busy = True
        for b in self.buttons:
            b.configure(state="disabled")
        ram = RAM_STEPS[round(self.slider.get())]
        threading.Thread(target=self.work, args=(ram, core_list), daemon=True).start()

    def work(self, ram, core_list):
        say = lambda kind, value: self.q.put((kind, value))
        try:
            if ram != self.ram:
                if self.engine:
                    self.engine.close()
                self.engine, self.ram, self.times = None, None, {}
                say("status", f"Allocating and filling {ram} GB of shared memory...")
                self.engine, self.ram = SharedEngine(ram), ram
            for p in sorted(set(core_list) | ({1} - set(self.times))):  # T1 is required
                say("status", f"Processing {self.engine.n} images on {p} core(s)...")
                self.times[p] = self.engine.process(p, lambda f: say("progress", f))
                rows = benchmark.metrics(self.times)
                say("rows", (p, rows))
            benchmark.save(rows)
            say("done", None)
        except Exception as e:
            say("status", f"Error: {e}")
            say("done", None)

    def poll(self):
        while not self.q.empty():
            kind, value = self.q.get()
            if kind == "status":
                self.status.configure(text=value)
            elif kind == "progress":
                self.progress.set(value)
            elif kind == "rows":
                p, rows = value
                _, t, s, e = next(r for r in rows if r[0] == p)
                self.progress.set(1)
                self.status.configure(text=f"p={p}: T={t:.2f}s  Speedup={s:.2f}  Efficiency={e:.0%}")
                benchmark.plot(self.fig, rows)
                self.canvas.draw()
            else:
                self.busy = False
                for b in self.buttons:
                    b.configure(state="normal")
        self.after(100, self.poll)

    def on_close(self):
        if self.busy:
            self.status.configure(text="Please wait for the current run to finish before closing.")
            return
        if self.engine:
            self.engine.close()
        self.quit()
