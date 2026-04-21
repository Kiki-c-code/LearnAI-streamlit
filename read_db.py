import sqlite3
import pandas as pd

#连接数据库并直接将表读取为dataframe
conn = sqlite3.connect('ai_resources.db')
df = pd.read_sql_query("select * from ai_analysis",conn)

print(df)