import multiprocessing as mp
from gui import App

if __name__ == "__main__":
    mp.freeze_support()
    App().mainloop()
