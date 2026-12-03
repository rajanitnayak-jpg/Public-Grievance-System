import mysql.connector

con = mysql.connector.connect(
    host="localhost",
    user="root",
    password="200519992628r"
)

cursor = con.cursor()
cursor.execute("CREATE DATABASE grievance_db")

print("Database created successfully!")

con.close()