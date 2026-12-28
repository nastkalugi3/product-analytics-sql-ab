# Dashboard design: what I did and why

[Русская версия](dashboard_design.ru.md)

The numbers and the logic of the dashboard come from the SQL in `sql/dashboard/` and
the definitions in [dashboard_spec.md](dashboard_spec.md). This note is only about
how the page looks and reads. The texts, comparisons and colours are in
`src/pa/dashboard.py`, the styles and the month charts in `src/pa/web/`.

| Principle | What the page does | Why |
|---|---|---|
| Headlines state the finding | The page title and the block titles are sentences with numbers ("Rio de Janeiro is second in sales, and 12.1% of its orders arrive late"). They are written in code from the query results, and a title makes a claim only when the data support it. | A reader gets the point without decoding the chart. |
| One "so what" line | Under the headline: June 2018 had the lowest late share in the window, so July's rise looks bigger than it is. | "+2.2 pp" alone looks alarming; the context says it is not. |
| Two plates, two questions | A plum plate for sales and an orange plate for late deliveries, each with one very big number. | The client's two responsibilities are visible in the first seconds. |
| The month is a control | A click on a month in either chart moves all figures above the map to it. The page only switches between texts prepared and tested in Python. | A static page answers "what about March?" without a BI server. |
| The main finding has its own chart | Late share and average review are two panels on one time axis, not one chart with two scales. Months above 10% late are orange in both. | Two scales on one chart can suggest any link; two panels show it honestly. |
| Colour by meaning | Orange: late or worse than average. Blue: better. Plum: sales. Grey: context. | When everything is coloured, nothing stands out. |
| Meaning does not rest on colour | Every change has an arrow and a sign, low seller reviews have a ▼, map tiles show the number. | Colour blindness is common. |
| Map of equal tiles | Every state is one tile, roughly in its place. States under 200 orders have a dashed outline. | On a real map Amazonas (147 orders) would hide Rio de Janeiro (12,654). |
| 1,000 dots instead of a funnel | One dot is about 99 orders; 971 are delivered. The step counts are listed below the dots. | The four funnel bars were almost the same length and showed nothing. |
| Sellers sorted for action | The biggest sellers, most late first, with the average as a dashed line. | The seller manager needs a list of whom to call. |
| Typography | One font, Montserrat, from ExtraBold numbers to Medium text; digits of equal width. | A strong size contrast gives the order of reading. |
| Phone layout | One column; charts are redrawn at the real width, so their text stays readable. | A scaled-down picture of a chart cannot be read on a phone. |

## What I took from other dashboards

The examples come from the Tableau Public "Viz of the Day" feed, July 2025 to December
2026: 358 works, 122 of them on business topics. The 48 with most favourites were
compared as pictures (with the help of an AI assistant). I took ideas, not layouts:

- [Color Encoded KPIs, Rubén Martínez](https://public.tableau.com/app/profile/rub.nm/viz/MasteringTableau2_KPIcollection1-ColorencodingforKPIcards/Dashboard):
  heavy type and white space; colour only for better or worse.
- [Utility Expense Tracker, Waqar Ahmed Shaikh](https://public.tableau.com/app/profile/waqar.ahmed.shaikh/viz/UtilityExpenseTracker-DesktopMobile/DesktopVersion):
  one dark plate for the main number; a tick on the column for the year before.
- [Superstore Performance Dashboard, Nikki Perry](https://public.tableau.com/app/profile/nikkiviz/viz/SuperstorePerformanceDashboard_17701564064270/Overview):
  a map of equal tiles.
- [Sales & Quotas, Cecily Santiago](https://public.tableau.com/app/profile/cecily.santiago/viz/SalesQuotas/SalesQuotas-RegionalOverview):
  orange only for what is below the norm, everything else grey.

Not taken, although common there: a side menu without real pages, a fake user profile,
ring charts, gradients and shadows.

## Choices I made and what they cost

- The font is embedded and the charts are drawn by a small script without a library, so
  the page is one file of about 170 KB that works offline. The cost: chart code that has
  to be maintained by hand.
- The weekly trend and the weekly GMV chart are gone. The week data is used for the Black
  Friday note only.
- The map, sellers and categories do not follow the month; the page says "whole period"
  next to each of them.
- The review axis starts at 3.6, not at 1; this is written on the chart. The changes
  would be invisible on the full scale.
- The limits for colours (1 pp, 0.1 points, 10% late in a month) are simulated, as in
  the spec.
- The page was checked in Chromium at widths of 1440, 1000, 768 and 390 pixels. It was
  not checked in Safari or Firefox, on a real phone, or with a screen reader.

## Sources

- Datawrapper, text in data visualizations:
  https://www.datawrapper.de/blog/text-in-data-visualizations
- Datawrapper, emphasize with colour:
  https://www.datawrapper.de/blog/emphasize-with-color-in-data-visualizations
- Financial Times, Visual Vocabulary (which chart for which question):
  https://github.com/Financial-Times/chart-doctor/tree/main/visual-vocabulary
- Andy Cotgreave, what business dashboard designers can learn from the Information Is
  Beautiful Awards: https://nightingaledvs.com/business-dashboard-designers-learn-from-iib/
- Cole Nussbaumer Knaflic, *Storytelling with Data*; Edward Tufte, *Beautiful Evidence*.

The Datawrapper and Financial Times pages and the books came to me as a research
summary; I did not re-read them while writing this note. Montserrat is used under the
SIL Open Font License 1.1 (`src/pa/web/MONTSERRAT_LICENSE.txt`).
