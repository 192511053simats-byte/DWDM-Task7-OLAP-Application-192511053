FRESHCART OLAP APPLICATION – TASK 7

Requirements:
  pip install -r requirements.txt

Generate data (choose one size):
  python generate_data.py --rows 1000
  python generate_data.py --rows 10000
  python generate_data.py --rows 100000
  python generate_data.py --rows 1000000

Run:
  streamlit run app.py

The generator creates warehouse.db (SQLite star schema) and fact_sales.csv
(independent source used for reconciliation). Random seed 42 makes the
synthetic dataset repeatable. Facts cover dates from 2024 to 2026.

Use the sidebar to choose an OLAP operation, dimension, hierarchy level and
filter values. For Pivot, select row and column dimensions. Click Run
reconciliation to compare the database count and sales total with the CSV.

The warehouse contains fact_sales and four dimensions: dim_date,
dim_product, dim_store and dim_customer. The measures are sales_amount
and quantity.


ROLAP vs MOLAP-style timing:
The generator creates molap_rollup and molap_drilldown materialized summary
tables in warehouse.db. In the application, choose “ROLAP vs MOLAP Timing”
to compare equivalent grouped queries against the detailed fact table and
the pre-aggregated summaries. Summary creation is completed during data
generation, before query timing is measured.
