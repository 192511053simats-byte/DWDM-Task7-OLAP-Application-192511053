import argparse, csv, random, sqlite3
from datetime import date, timedelta
from pathlib import Path

DB = Path("warehouse.db")
CSV = Path("fact_sales.csv")
PRODUCTS = [
("P01","Rice 5kg","Grocery","Food"),("P02","Wheat Flour","Grocery","Food"),
("P03","Cooking Oil","Grocery","Food"),("P04","Tea Pack","Beverages","Food"),
("P05","Coffee Pack","Beverages","Food"),("P06","Milk 1L","Dairy","Food"),
("P07","Cheese","Dairy","Food"),("P08","Yogurt","Dairy","Food"),
("P09","Soap","Personal Care","Household"),("P10","Shampoo","Personal Care","Household"),
("P11","Detergent","Cleaning","Household"),("P12","Floor Cleaner","Cleaning","Household"),
("P13","Notebook","Stationery","General"),("P14","Pen Pack","Stationery","General"),
("P15","Water Bottle","Accessories","General"),("P16","Lunch Box","Accessories","General"),
("P17","LED Bulb","Electronics","Electronics"),("P18","Headphones","Electronics","Electronics"),
("P19","Phone Charger","Electronics","Electronics"),("P20","Extension Board","Electronics","Electronics"),
("P21","Biscuits","Snacks","Food"),("P22","Juice","Beverages","Food"),
("P23","Toothpaste","Personal Care","Household"),("P24","Tissue Pack","Cleaning","Household")]
STORES = [
("S01","Chennai Central","Chennai","Tamil Nadu"),("S02","Tambaram Store","Chennai","Tamil Nadu"),
("S03","Coimbatore Store","Coimbatore","Tamil Nadu"),("S04","Madurai Store","Madurai","Tamil Nadu"),
("S05","Bengaluru North","Bengaluru","Karnataka"),("S06","Mysuru Store","Mysuru","Karnataka"),
("S07","Hyderabad Central","Hyderabad","Telangana"),("S08","Warangal Store","Warangal","Telangana"),
("S09","Kochi Store","Kochi","Kerala"),("S10","Thrissur Store","Thrissur","Kerala"),
("S11","Pune Store","Pune","Maharashtra"),("S12","Mumbai West","Mumbai","Maharashtra")]
SEGMENTS = ["Regular","Premium","Student","Wholesale"]

def main(n):
    random.seed(42)
    for p in (DB, CSV):
        if p.exists(): p.unlink()
    con = sqlite3.connect(DB); cur = con.cursor()
    cur.executescript("""
    PRAGMA journal_mode=WAL;
    CREATE TABLE dim_date(date_key INTEGER PRIMARY KEY, full_date TEXT, day INTEGER,
      month INTEGER, month_name TEXT, quarter TEXT, year INTEGER);
    CREATE TABLE dim_product(product_key INTEGER PRIMARY KEY, product_code TEXT,
      product_name TEXT, category TEXT, department TEXT);
    CREATE TABLE dim_store(store_key INTEGER PRIMARY KEY, store_code TEXT,
      store_name TEXT, city TEXT, state TEXT);
    CREATE TABLE dim_customer(customer_key INTEGER PRIMARY KEY, segment TEXT);
    CREATE TABLE fact_sales(sales_key INTEGER PRIMARY KEY, date_key INTEGER,
      product_key INTEGER, store_key INTEGER, customer_key INTEGER,
      quantity INTEGER, sales_amount REAL);
    """)
    start, end = date(2024,1,1), date(2026,12,31)
    dates=[]
    for x in range((end-start).days+1):
        d=start+timedelta(days=x)
        dates.append((int(d.strftime("%Y%m%d")),d.isoformat(),d.day,d.month,
                      d.strftime("%B"),f"Q{(d.month-1)//3+1}",d.year))
    cur.executemany("INSERT INTO dim_date VALUES (?,?,?,?,?,?,?)",dates)
    cur.executemany("INSERT INTO dim_product VALUES (?,?,?,?,?)",
                    [(i+1,*v) for i,v in enumerate(PRODUCTS)])
    cur.executemany("INSERT INTO dim_store VALUES (?,?,?,?,?)",
                    [(i+1,*v) for i,v in enumerate(STORES)])
    cur.executemany("INSERT INTO dim_customer VALUES (?,?)",
                    [(i+1,v) for i,v in enumerate(SEGMENTS)])
    keys=[x[0] for x in dates]; batch=[]; source_total=0.0
    with CSV.open("w",newline="",encoding="utf-8") as f:
        w=csv.writer(f); w.writerow(["date_key","product_key","store_key","customer_key","quantity","sales_amount"])
        for sid in range(1,n+1):
            rec=(sid,random.choice(keys),random.randint(1,24),random.randint(1,12),
                 random.randint(1,4),random.randint(1,8),round(random.uniform(30,2500)*random.randint(1,8),2))
            batch.append(rec); w.writerow(rec[1:]); source_total+=rec[-1]
            if len(batch)==10000:
                cur.executemany("INSERT INTO fact_sales VALUES (?,?,?,?,?,?,?)",batch)
                con.commit(); batch=[]
        if batch: cur.executemany("INSERT INTO fact_sales VALUES (?,?,?,?,?,?,?)",batch)
    cur.executescript("""
    CREATE INDEX idx_fact_date ON fact_sales(date_key);
    CREATE INDEX idx_fact_product ON fact_sales(product_key);
    CREATE INDEX idx_fact_store ON fact_sales(store_key);
    CREATE INDEX idx_fact_customer ON fact_sales(customer_key);

    -- MOLAP-style materialized summaries for faster grouped retrieval.
    CREATE TABLE molap_rollup AS
      SELECT d.year AS year, p.department AS department,
             SUM(f.sales_amount) AS sales_amount, SUM(f.quantity) AS units_sold
      FROM fact_sales f
      JOIN dim_date d ON f.date_key=d.date_key
      JOIN dim_product p ON f.product_key=p.product_key
      GROUP BY d.year,p.department;

    CREATE TABLE molap_drilldown AS
      SELECT d.year AS year, p.department AS department,
             p.category AS category, p.product_name AS product_name,
             SUM(f.sales_amount) AS sales_amount, SUM(f.quantity) AS units_sold
      FROM fact_sales f
      JOIN dim_date d ON f.date_key=d.date_key
      JOIN dim_product p ON f.product_key=p.product_key
      GROUP BY d.year,p.department,p.category,p.product_name;
    CREATE INDEX idx_molap_rollup ON molap_rollup(year,department);
    CREATE INDEX idx_molap_drilldown ON molap_drilldown(year,department,category);
    """)
    con.commit()
    db_total=cur.execute("SELECT ROUND(SUM(sales_amount),2) FROM fact_sales").fetchone()[0]
    count=cur.execute("SELECT COUNT(*) FROM fact_sales").fetchone()[0]
    con.close()
    print("DATA GENERATION COMPLETED")
    print(f"Fact rows created : {count:,}")
    print(f"Source CSV total  : {source_total:.2f}")
    print(f"Database total    : {db_total:.2f}")
    print("Created warehouse.db and fact_sales.csv")

if __name__=="__main__":
    ap=argparse.ArgumentParser()
    ap.add_argument("--rows",type=int,choices=[1000,10000,100000,1000000],default=10000)
    main(ap.parse_args().rows)
