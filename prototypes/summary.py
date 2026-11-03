import pandas as pd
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

# 2. Isolate the column we want to analyze
steps = df['total_steps']

# 3. Calculate the core statistics
total_numbers = len(steps)
mean_steps = steps.mean()
median_steps = steps.median()
max_steps = steps.max()
min_steps = steps.min()
std_dev = steps.std()

# 4. Find the specific number that caused the maximum steps
# idxmax() finds the row index where the maximum value occurs
max_index = steps.idxmax()
hardest_number = df.loc[max_index, 'start_number']

# 5. Print a clean, formatted report
print("=" * 45)
print(" COLLATZ CONJECTURE: SUMMARY STATISTICS")
print("=" * 45)
print(f"Total Numbers Analyzed : {total_numbers:,}")
print("-" * 45)
print(f"Mean (Average) Steps   : {mean_steps:.2f}")
print(f"Median Steps           : {median_steps:.0f}")
print(f"Standard Deviation     : {std_dev:.2f}")
print(f"Minimum Steps          : {min_steps}")
print(f"Maximum Steps          : {max_steps}")
print("-" * 45)
print(f"The 'hardest' number was {hardest_number:,}")
print(f"It took {max_steps} steps to reach 1.")
print("=" * 45)

# Bonus: If you want a quick one-liner for basic stats in the future, 
# you can simply use: print(df['total_steps'].describe())
