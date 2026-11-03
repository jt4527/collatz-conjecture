import pandas as pd
import matplotlib.pyplot as plt
import numpy as np
import sys

# 1. Load the dataset (using a sample for performance)
import os
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
file_path = os.path.join(ROOT, "collatz_data.csv")
try:
    # We read just the first 50,000 rows. Recalculating millions of rows 
    # inside a plotting script would take too long.
    df = pd.read_csv(file_path, nrows=50000)
except FileNotFoundError:
    print(f"Error: Could not find '{file_path}'.")
    sys.exit(1)

# 2. Define a function to count odd/even steps
def count_odd_even(n):
    odds = 0
    evens = 0
    while n > 1:
        if n % 2 == 0:
            n = n // 2
            evens += 1
        else:
            n = 3 * n + 1
            odds += 1
            
    # Avoid division by zero just in case the number 1 is passed
    if evens == 0: return 0 
    return odds / evens

# 3. Apply the calculation
print("Recalculating odd/even steps for the dataset...")
# We only calculate for numbers strictly greater than 1
plot_df = df[df['start_number'] > 1].copy()
plot_df['odd_even_ratio'] = plot_df['start_number'].apply(count_odd_even)

# 4. Configure the plot aesthetics
plt.style.use('dark_background')
plt.figure(figsize=(12, 7))

# 5. Plot the scatter of ratios
plt.scatter(
    plot_df['start_number'], 
    plot_df['odd_even_ratio'], 
    s=2, 
    alpha=0.6, 
    color='cyan',
    label='Calculated Ratio per Number'
)

# 6. Add the theoretical mathematical limit line
# For a sequence to collapse to 1, the ratio of growth (x3) to 
# shrinkage (/2) must be bounded by ln(2) / ln(3)
theoretical_limit = np.log(2) / np.log(3)
plt.axhline(
    y=theoretical_limit, 
    color='gold', 
    linestyle='--', 
    linewidth=2, 
    label=f'Theoretical Limit ($\\ln(2)/\\ln(3) \\approx {theoretical_limit:.4f}$)'
)

# 7. Apply titles and labels
plt.title('Collatz Conjecture: Ratio of Odd to Even Steps', fontsize=16, pad=15)
plt.xlabel('Starting Number', fontsize=12)
plt.ylabel('Ratio (Odd Steps / Even Steps)', fontsize=12)
plt.legend(fontsize=12, loc='lower right')

# 8. Format axes and grid
plt.grid(True, alpha=0.15, linestyle='--')
plt.gca().xaxis.set_major_formatter(plt.matplotlib.ticker.StrMethodFormatter('{x:,.0f}'))
plt.tight_layout()

# 9. Save and display
plt.savefig(os.path.join(HERE, 'collatz_ratio.png'), dpi=300, bbox_inches='tight')
print("Saved high-resolution image to 'collatz_ratio.png'")
plt.show()
