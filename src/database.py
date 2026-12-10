import os
import pandas as pd
from dotenv import load_dotenv
from sqlalchemy import URL, create_engine

load_dotenv()



query = '''
SELECT
  user_id,
  device_type_canonical,
  order_id,
  created_dt_msk,
  created_ts_msk,
  currency_code,
  revenue,
  tickets_count,
  created_dt_msk::date -  LAG(created_dt_msk::date) OVER (partition by user_id ORDER BY created_dt_msk) as days_since_prev,
  event_id,
  event_name_code as event_name,
  event_type_main,
  service_name,
  region_name,
  city_name
FROM afisha.purchases JOIN afisha.events using (event_id)
JOIN afisha.city using (city_id)
JOIN afisha.regions using (region_id)
WHERE device_type_canonical IN ('mobile','desktop') AND event_type_main != 'фильм' 
ORDER BY user_id ASC
'''

engine = create_engine(URL.create(
    drivername="postgresql+psycopg2",
    username=os.getenv("DB_USER"),
    password=os.getenv("DB_PWD"),
    host=os.getenv("DB_HOST"),
    port=int(os.getenv("DB_PORT", 6432)),
    database=os.getenv("DB_NAME"),
))

def get_sql_data():
    with engine.connect() as conn:
        return pd.read_sql_query(query, con=conn)