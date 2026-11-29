# Improvement plan

Work goes in this order. Each step is small, and you can test it on your PC before the next one starts.

## Phase 0: Get ready
| # | Step | Why |
|---|---|---|
| 0.1 | Make your own GitHub copy (a fork) of the project | So the changes are saved and you can download them |
| 0.2 | Add a small set of automated tests on demo photos | So each later change can be checked quickly |

## Phase 1: Make it work properly on Windows
| # | Step | Files | How you check it |
|---|---|---|---|
| 1.1 ✅ | Open every file as UTF-8 (fixes the crash on the emoji in `categories.json`) | `scripts/*.py` | Sort a small real folder on your PC without errors |
| 1.2 ✅ | Add `setup.bat` and `Start Photo Sorter.bat` | new files | Double-click opens the dashboard |
| 1.3 🟡 | Show Windows instructions in messages (e.g. `winget install ffmpeg`, not `brew`) | `scan.py`, `server.py`, `setup` | Read the messages |
| 1.4 | Hard links instead of full copies when on the same disk (no extra space) | `apply.py` | Disk free space barely changes after sorting |

## Phase 2: Speed for big libraries
| # | Step | Files | How you check it |
|---|---|---|---|
| 2.1 | Faster duplicate finder (index instead of comparing every pair) | `dupes.py` | Same duplicates found, much faster on 10,000+ files |
| 2.2 | Read each folder once when matching Google Takeout `.json` files | `scan.py` | A Takeout scan is much faster |
| 2.3 | Only scan new photos when the folder was scanned before | `scan.py`, `server.py` | Adding 50 photos takes seconds, not a full rescan |

## Phase 3: Better results
| # | Step | Files | How you check it |
|---|---|---|---|
| 3.1 | Read photo dates from camera data (EXIF), not only from Takeout | `scan.py` | Dates show for normal phone photos |
| 3.2 | Option: year folders inside each folder (`Food/2024`) | `apply.py`, dashboard | Toggle under Advanced |
| 3.3 | "Unsure" folder for photos Claude can't decide on, with a quick review | `label_claude.py`, `apply.py`, dashboard | Unsure photos appear for review |
| 3.4 | Keep the sharpest duplicate, not the biggest | `dupes.py` | Burst shots keep the best one |
| 3.5 | 3 frames per video preview instead of 1 | `scan.py`, `sheets.py` | Better video labels |
| 3.6 | Use GPS to group trips (e.g. "Goa, Dec 2023") | new step | Trip folders appear |

## Phase 4: New features (pick which ones later)
- 4.1 Undo a sort
- 4.2 Search ("receipts from March")
- 4.3 ✅ Group photos by person (faces): `scripts/faces.py`, "Sort by people" under Advanced

## Phase 5: Finish
- 5.1 Update README for Windows
- 5.2 Then move on to packaging (installer) and the Android app
