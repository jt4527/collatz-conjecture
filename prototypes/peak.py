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

# 2. Isolate the record-setters
# A new record occurs only when the current peak is strictly greater 
# than the highest peak seen in all previous rows.
previous_max = df['peak_value'].cummax().shift(1).fillna(0)
records_df = df[df['peak_value'] > previous_max]

print(f"Found {len(records_df)} record-setting numbers out of {len(df):,} total.")

# 3. Configure the plot aesthetics
plt.style.use('dark_background')
plt.figure(figsize=(12, 7))

# 4. Generate a line plot with markers for the records
plt.plot(
    records_df['start_number'], 
    records_df['peak_value'], 
    marker='o', 
    markersize=6,
    linestyle='-', 
    linewidth=1.5,
    color='gold',
    alpha=0.8
)

# 5. Apply logarithmic scale
plt.yscale('log')

# 6. Apply titles and labels
plt.title('Collatz Conjecture: Record-Setting Peak Values', fontsize=16, pad=15)
plt.xlabel('Starting Number', fontsize=12)
plt.ylabel('Peak Value Reached (Log Scale)', fontsize=12)

# 7. Format the axes and grid
plt.grid(True, alpha=0.15, linestyle='--')
plt.gca().xaxis.set_major_formatter(plt.matplotlib.ticker.StrMethodFormatter('{x:,.0f}'))
plt.tight_layout()

# 8. Save and display
plt.savefig(os.path.join(HERE, 'collatz_records.png'), dpi=300, bbox_inches='tight')
print("Saved high-resolution image to 'collatz_records.png'")
plt.show()
