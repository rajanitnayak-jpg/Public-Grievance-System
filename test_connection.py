import mysql.connector

try:
    connection = mysql.connector.connect(
        host="localhost",
        user="root",
        password="200519992628r",
        database="grievance_db",
        port=3306
    )

    if connection.is_connected():
        print("MySQL Server Connected Successfully!")

        cursor = connection.cursor()

        cursor.execute("SHOW DATABASES")

        print("\nAvailable Databases:")

        for database in cursor:
            print(database[0])

        cursor.close()
        connection.close()

except mysql.connector.Error as error:
    print("Connection Failed!")
    print(error)