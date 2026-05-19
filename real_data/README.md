# Real Data

Place private bank exports or real transaction workbooks in this folder when testing locally.

Files in this folder are ignored by git, so private financial data will not be committed.

Example:

```powershell
python main.py run-all --reset-db --data-dir real_data --report-path reports/real_data_dashboard.xlsx
```
