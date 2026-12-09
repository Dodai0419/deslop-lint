# Release notes 2.4

Search now returns in 40 ms at the 95th percentile, down from 310 ms.
We moved the index to a single SQLite file. Backups are one copy command.

Breaking change: the `q` parameter is now required. Old links redirect.
Thanks to the six people who reported the slow queries in March.
