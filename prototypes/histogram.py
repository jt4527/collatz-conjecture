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
    sys.exit(1)

# 2. Configure the plot aesthetics
plt.style.use('dark_background')
plt.figure(figsize=(12, 7))

# 3. Generate the histogram
# We use a high number of bins (150) to capture the fine, jagged structure 
# of the Collatz distribution rather than smoothing it out.
plt.hist(
    df['total_steps'], 
    bins=150, 
    color='cyan', 
    alpha=0.75,
    edgecolor='black',
    linewidth=0.5
)

# 4. Apply titles and labels
plt.title('Collatz Conjecture: Distribution of Total Steps', fontsize=16, pad=15)
plt.xlabel('Total Steps to Reach 1', fontsize=12)
plt.ylabel('Frequency (Number of Starting Integers)', fontsize=12)

# 5. Format the axes and grid
plt.grid(True, alpha=0.15, linestyle='--')
# Formats the Y-axis numbers with commas 
plt.gca().yaxis.set_major_formatter(plt.matplotlib.ticker.StrMethodFormatter('{x:,.0f}'))
plt.tight_layout()

# 6. Save and display
plt.savefig(os.path.join(HERE, 'collatz_histogram.png'), dpi=300, bbox_inches='tight')
print("Saved high-resolution image to 'collatz_histogram.png'")
plt.show()
