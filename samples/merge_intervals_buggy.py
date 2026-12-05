# Code produced by a small local model for tasks/merge_intervals.md.
# It looks right and passes the task's own examples, but it has two hidden bugs:
#   1. it sorts the caller's list in place (the task forbids modifying the input)
#   2. it reuses the caller's inner lists and then edits them while merging
def merge_intervals(intervals: list[list[int]]) -> list[list[int]]:
    if not intervals:
        return []
    intervals.sort(key=lambda x: x[0])
    merged = [intervals[0]]
    for i in range(1, len(intervals)):
        current_interval = intervals[i]
        last_merged = merged[-1]
        current_start, current_end = last_merged
        next_start, next_end = current_interval
        if next_start <= current_end:
            last_merged[1] = max(current_end, next_end)
        else:
            merged.append(current_interval)
    return merged
