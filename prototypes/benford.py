import pandas as pd
import numpy as np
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

# 2. Extract the leading digit
# Convert the peak_value to a string, take the first character, and convert back to an integer
df['leading_digit'] = df['peak_value'].astype(str).str[0].astype(int)

# 3. Calculate observed frequencies
# value_counts(normalize=True) gives the percentage, sort_index() keeps digits 1-9 in order
observed_freq = df['leading_digit'].value_counts(normalize=True).sort_index() * 100

# Ensure all digits from 1 to 9 are represented, even if missing from the dataset
observed_freq = observed_freq.reindex(range(1, 10), fill_value=0)

# 4. Calculate expected frequencies based on Benford's Law
digits = np.arange(1, 10)
# Formula: P(d) = log10(1 + 1/d)
expected_freq = np.log10(1 + 1 / digits) * 100

# 5. Configure the plot aesthetics
plt.style.use('dark_background')
plt.figure(figsize=(10, 6))

# 6. Plot Observed vs Expected
# Bar chart for your actual dataset
plt.bar(
    digits, 
    observed_freq, 
    color='cyan', 
    alpha=0.7, 
    label='Observed Peaks'
)

# Line/scatter overlay for perfect Benford's Law distribution
plt.plot(
    digits, 
    expected_freq, 
    color='gold', 
    marker='o', 
    linestyle='dashed', 
    linewidth=2, 
    markersize=8, 
    label="Benford's Law Expected"
)

# 7. Apply titles and labels
plt.title("Do Collatz Peaks Obey Benford's Law?", fontsize=16, pad=15)
plt.xlabel('Leading Digit', fontsize=12)
plt.ylabel('Frequency (%)', fontsize=12)
plt.xticks(digits)
plt.legend(fontsize=12)

# 8. Add data labels to the bars
for i, v in enumerate(observed_freq):
    plt.text(i + 1, v + 1, f"{v:.1f}%", ha='center', color='white', fontsize=10)

plt.tight_layout()

# 9. Save and display
plt.savefig(os.path.join(HERE, 'collatz_benford.png'), dpi=300, bbox_inches='tight')
print("Saved high-resolution image to 'collatz_benford.png'")
plt.show()
