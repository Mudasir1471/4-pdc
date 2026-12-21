"""Zero-copy shared-memory engine + multiprocessing.Pool execution."""
import glob, os, shutil, time
import multiprocessing as mp
from multiprocessing import shared_memory
import numpy as np
import psutil
from PIL import Image

H, W = 1080, 1920
GB = 1024 ** 3
_W = {}  # per-worker handles to the shared buffers


def _init(in_name, out_name, n, counter):
    """Runs once per worker: attach by NAME, so no image data is pickled."""
    a, b = shared_memory.SharedMemory(name=in_name), shared_memory.SharedMemory(name=out_name)
    _W.update(shm=(a, b), counter=counter,
              src=np.ndarray((n, H, W, 3), np.uint8, buffer=a.buf),
              dst=np.ndarray((n, H, W), np.uint8, buffer=b.buf))


def _generate(start, end):
    ramp = np.linspace(0, 191, W, dtype=np.uint8)[None, :, None]
    for i in range(start, end):
        noise = np.random.default_rng(i).integers(0, 64, (H, W, 3), dtype=np.uint8)
        _W["src"][i] = ramp + noise


def _process(start, end):
    """CPU-bound: grayscale -> 3x blur -> Sobel edges. Each worker owns its own slice."""
    for i in range(start, end):
        rgb = _W["src"][i]  # view into shared RAM, not a copy
        g = rgb[..., 0] * np.float32(.299) + rgb[..., 1] * np.float32(.587) + rgb[..., 2] * np.float32(.114)
        for _ in range(3):
            g[1:-1] = (g[:-2] + g[1:-1] + g[2:]) / 3
            g[:, 1:-1] = (g[:, :-2] + g[:, 1:-1] + g[:, 2:]) / 3
        gx = g[:-2, 2:] + 2 * g[1:-1, 2:] + g[2:, 2:] - g[:-2, :-2] - 2 * g[1:-1, :-2] - g[2:, :-2]
        gy = g[2:, :-2] + 2 * g[2:, 1:-1] + g[2:, 2:] - g[:-2, :-2] - 2 * g[:-2, 1:-1] - g[:-2, 2:]
        _W["dst"][i] = 0
        _W["dst"][i, 1:-1, 1:-1] = np.clip(np.hypot(gx, gy), 0, 255)
        with _W["counter"].get_lock():  # the only shared mutable state
            _W["counter"].value += 1


class SharedEngine:
    def __init__(self, ram_gb, folder="sample_data"):
        self.n = int(ram_gb * GB // (H * W * 4))  # 3 bytes input + 1 byte output per pixel
        need = self.n * H * W * 4
        free = psutil.virtual_memory().available
        if os.path.isdir("/dev/shm"):  # Linux caps shared memory here
            free = min(free, shutil.disk_usage("/dev/shm").free)
        if need > free * 0.85:
            raise MemoryError(f"Need {need/GB:.1f} GB, only {free/GB:.1f} GB usable. Lower the slider.")
        self.ctx = mp.get_context("spawn")  # same behaviour on Windows/Linux/macOS
        self.shm_in = self.shm_out = None
        try:
            self.shm_in = shared_memory.SharedMemory(create=True, size=self.n * H * W * 3)
            self.shm_out = shared_memory.SharedMemory(create=True, size=self.n * H * W)
            self._load(folder)
        except BaseException:
            self.close()
            raise

    def _load(self, folder):
        files = sorted(glob.glob(os.path.join(folder, "*.png")) + glob.glob(os.path.join(folder, "*.jpg")))
        if not files:
            self._run(_generate, os.cpu_count())
            return
        src = np.ndarray((self.n, H, W, 3), np.uint8, buffer=self.shm_in.buf)
        for k, path in enumerate(files[:self.n]):
            with Image.open(path) as im:
                src[k] = np.asarray(im.convert("RGB").resize((W, H)))
        for i in range(len(files), self.n):  # repeat samples to fill the budget
            src[i] = src[i % len(files)]

    def _run(self, func, cores, progress=None):
        counter = self.ctx.Value("i", 0)
        size = max(1, self.n // (cores * 4))  # several chunks per worker balances load
        chunks = [(s, min(s + size, self.n)) for s in range(0, self.n, size)]
        args = (self.shm_in.name, self.shm_out.name, self.n, counter)
        with self.ctx.Pool(cores, initializer=_init, initargs=args) as pool:
            pool.starmap(_generate, [(0, 0)] * cores, chunksize=1)  # warm-up
            t0 = time.perf_counter()
            result = pool.starmap_async(func, chunks, chunksize=1)
            while not result.ready():
                result.wait(0.2)
                if progress:
                    progress(counter.value / self.n)
            result.get()  # re-raise worker errors
            elapsed = time.perf_counter() - t0
            pool.close()
            pool.join()
        return elapsed

    def process(self, cores, progress=None):
        return self._run(_process, cores, progress)

    def close(self):
        for shm in (self.shm_in, self.shm_out):
            if shm:
                shm.close()
                shm.unlink()
        self.shm_in = self.shm_out = None
