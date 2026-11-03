import tkinter as tk
import threading
import json
import csv
import os

import os
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
STATE_FILE = os.path.join(HERE, "collatz_state.json")
# You may want to change this filename to "collatz_data_v2.csv" to preserve your old run
LOG_FILE = os.path.join(ROOT, "collatz_data.csv")
BATCH_SIZE = 1000

def calculate_collatz(n):
    """Calculates the sequence and returns total, peak, odd, and even steps."""
    total_steps = 0
    odd_steps = 0
    even_steps = 0
    peak_val = n

    while n != 1:
        if n % 2 == 0:
            n = n // 2
            even_steps += 1
        else:
            n = 3 * n + 1
            odd_steps += 1

        if n > peak_val:
            peak_val = n

        total_steps += 1

    return total_steps, peak_val, odd_steps, even_steps


class CollatzExplorerGUI:
    def __init__(self, root):
        self.root = root
        self.root.title("Collatz Explorer")
        self.root.geometry("350x200")

        self.running = False
        self.current_n = self.load_state()

        # --- GUI Elements ---
        self.status_var = tk.StringVar()
        self.status_var.set(f"Ready.\nNext number to test: {self.current_n:,}")

        self.status_label = tk.Label(root, textvariable=self.status_var, font=("Arial", 11), pady=20)
        self.status_label.pack()

        # Start Button
        self.start_btn = tk.Button(root, text="Start", command=self.start_processing,
                                   width=15, bg="#4CAF50", fg="white", font=("Arial", 10, "bold"))
        self.start_btn.pack(pady=5)

        # Stop Button
        self.stop_btn = tk.Button(root, text="Stop", command=self.stop_processing, state=tk.DISABLED,
                                  width=15, bg="#f44336", fg="white", font=("Arial", 10, "bold"))
        self.stop_btn.pack(pady=5)

    def load_state(self):
        if os.path.exists(STATE_FILE):
            try:
                with open(STATE_FILE, 'r') as f:
                    data = json.load(f)
                    return data.get('next_number', 1)
            except json.JSONDecodeError:
                return 1
        return 1

    def save_state(self):
        with open(STATE_FILE, 'w') as f:
            json.dump({'next_number': self.current_n}, f)

    def start_processing(self):
        if not self.running:
            self.running = True
            self.start_btn.config(state=tk.DISABLED)
            self.stop_btn.config(state=tk.NORMAL)
            self.status_var.set(f"Running...\nStarting at {self.current_n:,}")

            self.worker_thread = threading.Thread(target=self.process_loop, daemon=True)
            self.worker_thread.start()

    def stop_processing(self):
        if self.running:
            self.running = False
            self.status_var.set("Stopping...\nFinishing current batch.")
            self.stop_btn.config(state=tk.DISABLED)

    def update_gui_status(self, message, stopped=False):
        self.status_var.set(message)
        if stopped:
            self.start_btn.config(state=tk.NORMAL)
            self.stop_btn.config(state=tk.DISABLED)

    def process_loop(self):
        file_exists = os.path.exists(LOG_FILE)

        with open(LOG_FILE, 'a', newline='') as csvfile:
            # Added odd_steps and even_steps to the CSV structure
            fieldnames = ['start_number', 'total_steps', 'peak_value', 'odd_steps', 'even_steps']
            writer = csv.DictWriter(csvfile, fieldnames=fieldnames)

            if not file_exists:
                writer.writeheader()

            while self.running:
                total, peak, odd, even = calculate_collatz(self.current_n)
                writer.writerow({
                    'start_number': self.current_n,
                    'total_steps': total,
                    'peak_value': peak,
                    'odd_steps': odd,
                    'even_steps': even
                })

                self.current_n += 1

                if self.current_n % BATCH_SIZE == 0:
                    self.save_state()
                    csvfile.flush()
                    self.root.after(0, self.update_gui_status, f"Processing...\nReached {self.current_n:,}")

        self.save_state()
        self.root.after(0, self.update_gui_status, f"Stopped.\nState saved at {self.current_n:,}.", True)

if __name__ == "__main__":
    root = tk.Tk()
    app = CollatzExplorerGUI(root)

    def on_closing():
        if app.running:
            app.running = False
            app.save_state()
        root.destroy()

    root.protocol("WM_DELETE_WINDOW", on_closing)
    root.mainloop()
