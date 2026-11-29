# Audience feedback

Put real numbers here and the writer will read them before every new episode.

Use a CSV file in this folder (any name ending in `.csv`), one row per episode, like `example.csv.txt`
(rename it to `.csv` to use it). Columns: `episode,platform,views,likes,comments,shares,avg_watch_seconds,notes`.
Only the `episode` column is required; leave the rest empty if you don't have them.

Until a file with rows exists, the writer is told there is **no audience data** and works from the series bible and
the internal review only. The quality report of each episode says which kind of information was used.
