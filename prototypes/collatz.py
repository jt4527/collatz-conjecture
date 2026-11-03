import json
import csv
import os
import sys

import os
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
STATE_FILE = os.path.join(HERE, "collatz_state.json")
LOG_FILE = os.path.join(ROOT, "collatz_data.csv")
BATCH_SIZE = 10000  # Saves state and flushes to disk every 10,000 numbers

def calculate_collatz(n):
    """Calculates the sequence and returns total steps and the peak value reached."""
    steps = 0
    peak_val = n

    while n != 1:
        if n % 2 == 0:
            n = n // 2
        else:
            n = 3 * n + 1

        if n > peak_val:
            peak_val = n

        steps += 1

    return steps, peak_val

def load_state():
    """Loads the next number to process from the JSON state file."""
    if os.path.exists(STATE_FILE):
        try:
            with open(STATE_FILE, 'r') as f:
                data = json.load(f)
                return data.get('next_number', 1)
        except json.JSONDecodeError:
            print("State file corrupted. Starting from 1.")
            return 1
    return 1

def save_state(n):
    """Saves the current position to the JSON state file."""
    with open(STATE_FILE, 'w') as f:
        json.dump({'next_number': n}, f)

def main():
    current_n = load_state()
    print(f"Starting Collatz Explorer at number: {current_n}")
    print("Press Ctrl+C to safely pause and save state.\n")

    file_exists = os.path.exists(LOG_FILE)

    # Open CSV in append mode
    with open(LOG_FILE, 'a', newline='') as csvfile:
        fieldnames = ['start_number', 'total_steps', 'peak_value']
        writer = csv.DictWriter(csvfile, fieldnames=fieldnames)

        if not file_exists:
            writer.writeheader()

        try:
            while True:
                steps, peak = calculate_collatz(current_n)
                writer.writerow({
                    'start_number': current_n,
                    'total_steps': steps,
                    'peak_value': peak
                })

                current_n += 1

                # Periodically flush to disk to balance safety and performance
                if current_n % BATCH_SIZE == 0:
                    save_state(current_n)
                    csvfile.flush()
                    sys.stdout.write(f"\rProcessed up to {current_n:,}...")
                    sys.stdout.flush()

        except KeyboardInterrupt:
            # Captures Ctrl+C to ensure a safe shutdown
            print(f"\n\nHalting safely. Saving state at {current_n}...")
            save_state(current_n)
            print("State saved. You can resume this process later.")
            sys.exit(0)

if __name__ == "__main__":
    main()
