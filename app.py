import sys
from pathlib import Path
import tkinter as tk

ROOT_DIR = Path(__file__).resolve().parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from ui.main_window import MlStudioMainWindow

def main() -> None:
    root = tk.Tk()
    MlStudioMainWindow(root)
    root.mainloop()

if __name__ == "__main__":
    main()
