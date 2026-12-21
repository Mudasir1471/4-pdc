<img width="960" height="540" alt="Capture1" src="https://github.com/user-attachments/assets/c6d46204-e910-4e53-8088-1fb908740601" />

<img width="960" height="540" alt="Capture" src="https://github.com/user-attachments/assets/1e434be8-a814-4b05-9086-7865cd4d4f65" />
<img width="960" height="540" alt="Capture3" src="https://github.com/user-attachments/assets/1f990c3b-2217-400d-8729-10b4568fbf76" />











## Setup
Python 3.9+. 8 GB RAM minimum; 32 GB recommended for the 16/24 GB settings.

    pip install -r requirements.txt
    python make_samples.py     # optional; synthetic images are used otherwise
    python main.py             # GUI
    python benchmark.py 4      # command-line benchmark with a 4 GB budget

## Files
- `main.py`: entry point
- `gui.py`: RAM slider, core dropdown, telemetry, graphs
- `shared_engine.py`: shared memory, chunking, process pool
- `benchmark.py`: T1, Tp, speedup, efficiency, plots

## Architecture
1. The parent creates two `SharedMemory` blocks: input `(N,1080,1920,3)` and output `(N,1080,1920)`.
2. Workers attach by name. Only names and `(start, end)` indices are pickled, never pixels.
3. NumPy views map directly onto the blocks. Temporary arrays are still made inside each worker while filtering.
4. Workers write disjoint slices, so pixel data needs no lock. The progress counter is lock-protected.
5. Separate processes each have their own GIL.

The RAM slider sets the dataset size (about 500 images at 4 GB). It does not include worker temporaries.

## Method
Each image is converted to grayscale, blurred three times and Sobel filtered. Timing covers processing only,
not data loading or pool start-up. S = T1 / Tp, E = S / p.

## Results
Run the full benchmark, then fill in this table from `results/benchmark.csv`.

| Cores | Time (s) | Speedup | Efficiency |
|---|---|---|---|
| 1 | | | |
| 2 | | | |
| 4 | | | |
| 8 | | | |
| 16 | | | |

![Benchmark](results/benchmark.png)

**Analysis:** write your observations here. Speedup usually falls below ideal because of memory bandwidth limits,
hyper-threading (logical cores are not physical cores), oversubscription and the serial share of the work.

## Screenshots
Add `screenshots/dashboard.png` and `screenshots/run.gif`, then link them here.

## Notes
On Linux, shared memory is limited by `/dev/shm` (often half of RAM).
