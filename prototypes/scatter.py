import pandas as pd
import matplotlib.pyplot as plt
import sys

# 1. Load the dataset
import os
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
file_path = os.path.join(ROOT, "collatz_data.csv")
try:
    df = pd.read_csv(file_path)
except FileNotFoundError:
    print(f"Error: Could not find '{file_path}'.")
    print("Ensure this script is saved in the same folder as your CSV.")
    sys.exit(1)

# 2. Configure the plot aesthetics
plt.style.use('dark_background')  # Creates the "starry night" effect
plt.figure(figsize=(12, 7))

# 3. Generate the scatter plot
# s=1 keeps the dots tiny to prevent overlapping blobs
# alpha=0.5 adds transparency so dense clusters appear brighter
plt.scatter(
    df['start_number'], 
    df['total_steps'], 
    s=1, 
    alpha=0.5, 
    color='cyan'
)

# 4. Apply titles and labels
plt.title('Collatz Conjecture: Stopping Times', fontsize=16, pad=15)
plt.xlabel('Starting Number', fontsize=12)
plt.ylabel('Total Steps to Reach 1', fontsize=12)

# 5. Format the axes and grid
plt.grid(True, alpha=0.15, linestyle='--')
# Formats axis numbers with commas (e.g., 10,000 instead of 10000)
plt.gca().xaxis.set_major_formatter(plt.matplotlib.ticker.StrMethodFormatter('{x:,.0f}'))
plt.tight_layout()

# 6. Save a high-resolution copy, then display the interactive window
plt.savefig(os.path.join(HERE, 'collatz_scatter.png'), dpi=300, bbox_inches='tight')
print("Saved high-resolution image to 'collatz_scatter.png'")
plt.show()
