import csv, sqlite3, time
from pathlib import Path
import pandas as pd
import streamlit as st

DB=Path("warehouse.db"); SOURCE=Path("fact_sales.csv")
LEVELS={
 "Time":{"Day":"d.full_date","Month":"d.month_name","Quarter":"d.quarter","Year":"d.year"},
 "Product":{"Product":"p.product_name","Category":"p.category","Department":"p.department"},
 "Store":{"Store":"s.store_name","City":"s.city","State":"s.state"},
 "Customer":{"Segment":"c.segment"}}
JOINS=""" FROM fact_sales f
 JOIN dim_date d ON f.date_key=d.date_key
 JOIN dim_product p ON f.product_key=p.product_key
 JOIN dim_store s ON f.store_key=s.store_key
 JOIN dim_customer c ON f.customer_key=c.customer_key """
ALIASES={"Time":"d","Product":"p","Store":"s","Customer":"c"}

st.set_page_config(page_title="FreshCart OLAP",layout="wide")
st.title("FreshCart – OLAP Analysis Application")
st.caption("Interactive roll-up, drill-down, slice, dice and pivot")
if not DB.exists():
    st.error("Warehouse not found. Generate it first.")
    st.code("python generate_data.py --rows 10000")
    st.stop()
con=sqlite3.connect(DB)
row_count=con.execute("SELECT COUNT(*) FROM fact_sales").fetchone()[0]
st.sidebar.header("OLAP input")
operation=st.sidebar.selectbox("Operation",["Roll-up","Drill-down","Slice","Dice","Pivot","ROLAP vs MOLAP Timing"])
dimension=st.sidebar.selectbox("Dimension",list(LEVELS))
level=st.sidebar.selectbox("Hierarchy level",list(LEVELS[dimension]))
filter_dim=st.sidebar.selectbox("Filter dimension",["None"]+list(LEVELS))
filter_vals=[]; where=""; params=[]
if filter_dim!="None":
    filter_level=st.sidebar.selectbox("Filter level",list(LEVELS[filter_dim]))
    expr=LEVELS[filter_dim][filter_level]
    vals=[r[0] for r in con.execute(f"SELECT DISTINCT {expr} {JOINS} ORDER BY 1").fetchall()]
    filter_vals=st.sidebar.multiselect("Filter value(s)",vals)
    if filter_vals:
        where=f" WHERE {expr} IN ({','.join(['?']*len(filter_vals))})"; params=filter_vals

def grouped(dim,lvl):
    expr=LEVELS[dim][lvl]
    q=f"SELECT {expr} AS Level, ROUND(SUM(f.sales_amount),2) AS Sales, SUM(f.quantity) AS Units {JOINS} {where} GROUP BY {expr} ORDER BY {expr}"
    return pd.read_sql_query(q,con,params=params)

st.info(f"Loaded fact rows: {row_count:,}")
if operation in ("Roll-up","Drill-down"):
    st.subheader(f"{operation}: {dimension} by {level}")
    st.write("Select a higher hierarchy level for roll-up or a more detailed level for drill-down.")
    t=time.perf_counter(); result=grouped(dimension,level); elapsed=time.perf_counter()-t
    st.dataframe(result,use_container_width=True)
    st.metric("Query time (seconds)",f"{elapsed:.6f}")
    st.metric("Sales total (₹)",f"{result.Sales.sum():,.2f}")
elif operation in ("Slice","Dice"):
    st.subheader(f"{operation}: Filtered sales")
    if filter_dim=="None" or not filter_vals:
        st.warning("Choose a filter dimension and value(s) in the sidebar.")
    elif operation=="Slice" and len(filter_vals)!=1:
        st.warning("For Slice, select exactly one filter value.")
    elif operation=="Dice" and len(filter_vals)<2:
        st.warning("For Dice, select at least two filter values.")
    else:
        result=grouped(dimension,level)
        st.dataframe(result,use_container_width=True)
        st.metric("Filtered sales (₹)",f"{result.Sales.sum():,.2f}")
        st.write("Slice applies one selected value. Dice applies two or more selected values to form a smaller sub-cube.")
elif operation == "ROLAP vs MOLAP Timing":
    st.subheader("ROLAP and MOLAP-style query time comparison")
    st.write("The same sales summaries are queried from detailed fact rows (ROLAP) and pre-aggregated summary tables (MOLAP-style).")
    rolap_roll = """SELECT d.year,p.department,ROUND(SUM(f.sales_amount),2) AS sales_amount
      FROM fact_sales f JOIN dim_date d ON f.date_key=d.date_key
      JOIN dim_product p ON f.product_key=p.product_key
      GROUP BY d.year,p.department"""
    molap_roll = "SELECT year,department,ROUND(SUM(sales_amount),2) AS sales_amount FROM molap_rollup GROUP BY year,department"
    rolap_detail = """SELECT d.year,p.department,p.category,p.product_name,ROUND(SUM(f.sales_amount),2) AS sales_amount
      FROM fact_sales f JOIN dim_date d ON f.date_key=d.date_key
      JOIN dim_product p ON f.product_key=p.product_key
      GROUP BY d.year,p.department,p.category,p.product_name"""
    molap_detail = "SELECT year,department,category,product_name,ROUND(SUM(sales_amount),2) AS sales_amount FROM molap_drilldown GROUP BY year,department,category,product_name"
    def timed_query(query):
        start=time.perf_counter(); frame=pd.read_sql_query(query,con); duration=time.perf_counter()-start
        return frame,duration
    rr,rt=timed_query(rolap_roll); mr,mt=timed_query(molap_roll)
    rd,rtd=timed_query(rolap_detail); md,mtd=timed_query(molap_detail)
    timing=pd.DataFrame([
      {"Operation":"Roll-up","Storage":"ROLAP fact table","Time (seconds)":rt},
      {"Operation":"Roll-up","Storage":"MOLAP summary","Time (seconds)":mt},
      {"Operation":"Drill-down","Storage":"ROLAP fact table","Time (seconds)":rtd},
      {"Operation":"Drill-down","Storage":"MOLAP summary","Time (seconds)":mtd}])
    st.dataframe(timing,use_container_width=True)
    st.write("The result totals are checked before comparing timings.")
    st.write(f"Roll-up totals – ROLAP: ₹{rr.sales_amount.sum():,.2f}; MOLAP: ₹{mr.sales_amount.sum():,.2f}")
    st.write(f"Drill-down totals – ROLAP: ₹{rd.sales_amount.sum():,.2f}; MOLAP: ₹{md.sales_amount.sum():,.2f}")
    if abs(rr.sales_amount.sum()-mr.sales_amount.sum())<0.02 and abs(rd.sales_amount.sum()-md.sales_amount.sum())<0.02:
        st.success("PASS – ROLAP and MOLAP-style summaries return matching totals.")
    else:
        st.error("CHECK – summary totals do not match.")
else:
    st.subheader("Pivot: Compare two dimensions")
    a,b=st.columns(2)
    with a:
        rd=st.selectbox("Row dimension",list(LEVELS),index=1)
        rl=st.selectbox("Row level",list(LEVELS[rd]))
    with b:
        cd=st.selectbox("Column dimension",list(LEVELS),index=0)
        cl=st.selectbox("Column level",list(LEVELS[cd]))
    if rd==cd and rl==cl: st.warning("Choose different dimensions or levels.")
    else:
        re,ce=LEVELS[rd][rl],LEVELS[cd][cl]
        q=f"SELECT {re} AS RowValue,{ce} AS ColValue,ROUND(SUM(f.sales_amount),2) AS Sales {JOINS} {where} GROUP BY {re},{ce}"
        t=time.perf_counter(); raw=pd.read_sql_query(q,con,params=params); elapsed=time.perf_counter()-t
        st.dataframe(raw.pivot_table(index="RowValue",columns="ColValue",values="Sales",aggfunc="sum",fill_value=0),use_container_width=True)
        st.metric("Query time (seconds)",f"{elapsed:.6f}")

st.divider()
st.subheader("Independent reconciliation")
st.write("Compare the warehouse grand total with an independent sum from the generated CSV source.")
if st.button("Run reconciliation"):
    db_total=round(con.execute("SELECT SUM(sales_amount) FROM fact_sales").fetchone()[0] or 0,2)
    csv_total=0.0; csv_rows=0
    if not SOURCE.exists(): st.error("fact_sales.csv is missing.")
    else:
        with SOURCE.open(newline="",encoding="utf-8") as f:
            for r in csv.DictReader(f):
                csv_rows+=1; csv_total+=float(r["sales_amount"])
        csv_total=round(csv_total,2)
        st.write(f"Database rows: {row_count:,} | CSV rows: {csv_rows:,}")
        st.write(f"Database total: ₹{db_total:,.2f}")
        st.write(f"CSV total: ₹{csv_total:,.2f}")
        if row_count==csv_rows and abs(db_total-csv_total)<0.02:
            st.success("PASS – row counts and grand totals match.")
        else: st.error("CHECK – source and warehouse values do not match.")
con.close()
