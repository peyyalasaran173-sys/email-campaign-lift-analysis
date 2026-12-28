# Power BI dashboard guide

The dashboard has five pages: Summary, Profitability, Customer groups, Method and Statistics. It is written for a marketing manager. There are two ways to open it in the free Power BI Desktop (Windows).

## Open the finished file

1. Download [email_campaign_executive.pbix](email_campaign_executive.pbix) and open it in Power BI Desktop.
2. The data is inside the file, so nothing needs to be installed, run or refreshed.
3. Change page with the buttons at the top (in Power BI Desktop, hold Ctrl while clicking), or with the page tabs at the bottom. The dropdowns on the Profitability and Customer groups pages work.

If you close it, there is no need to save.

## Open the Power BI project (source form)

The same report is stored as text files in `report_executive/`, so its model and visuals can be read and compared. It holds no data.

1. Create the data files first. With Python 3.12, run `python -m pip install -r requirements.txt` and then `python run_all.py` from the project folder. The large customer file, `data/fact_customers.csv`, is not stored in the repository.
2. Open `report_executive/email_campaign_executive.pbip` in a recent version of Power BI Desktop.
3. Open the data transformation window (Power Query) and change the `DataFolder` parameter. It holds the author's own path. Set it to the full path of this `powerbi/data` folder on your computer, and keep the final backslash, for example `C:\Users\you\email-campaign\powerbi\data\`.
4. Apply the change and refresh. Loading 1,000,000 rows takes a while.

## Where things come from

| File | What it holds |
|---|---|
| `measures.dax.md` | The analysis measures |
| `measures_executive.dax.md` | Wording and layout measures for the dashboard |
| `model_reference.md` | Data queries, used by the report generator, and notes on the base model |
| `theme.json` | Colours |
| `executive_expected_values.json` | Values the dashboard is checked against |
| `../src/build_executive_report.py` | Writes the project in `report_executive/` |
| `../src/check_executive_report.py` | Checks the project against the data (the model checks need Windows with Power BI Desktop) |

The customer table holds 64,000 real rows and 936,000 simulated rows. All findings come from the 64,000 real customers.
