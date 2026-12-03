import mysql.connector
import requests

# MySQL configuration
DB_CONFIG = {
    "host": "localhost",
    "user": "root",
    "password": "200519992628r",
    "database": "grievance_db"
}

BASE_URL = "http://127.0.0.1:5000"

try:
    # Connect to MySQL
    con = mysql.connector.connect(**DB_CONFIG)
    cursor = con.cursor()

    print("\n========== STEP 6 ==========")
    print("CHECK WHETHER COMPLAINT IS SAVED")

    cursor.execute("SELECT * FROM complaints")
    complaints = cursor.fetchall()

    if complaints:
        for complaint in complaints:
            print(complaint)

        complaint_id = complaints[0][0]
        print("Complaint saved successfully!")
        print("Complaint ID:", complaint_id)

    else:
        print("No complaints found.")
        print("Submit a complaint first.")
        cursor.close()
        con.close()
        raise SystemExit

    cursor.close()
    con.close()

    # STEP 7: View all complaints
    print("\n========== STEP 7 ==========")
    print("TEST VIEWING ALL COMPLAINTS")

    response = requests.get(BASE_URL + "/complaints")

    print("Status Code:", response.status_code)
    print("All Complaints:", response.text)

    # STEP 8: Track one complaint
    print("\n========== STEP 8 ==========")
    print("TEST COMPLAINT TRACKING")

    track_url = BASE_URL + "/complaints/" + str(complaint_id)

    response = requests.get(track_url)

    print("Status Code:", response.status_code)
    print("Tracked Complaint:", response.text)

    # STEP 9: Update complaint status
    print("\n========== STEP 9 ==========")
    print("TEST UPDATING COMPLAINT STATUS")

    update_data = {
        "status": "In Progress"
    }

    response = requests.patch(
        track_url,
        json=update_data
    )

    print("Status Code:", response.status_code)
    print("Update Response:", response.text)

    # Verify updated status directly in MySQL
    print("\nVERIFY UPDATED STATUS")

    con = mysql.connector.connect(**DB_CONFIG)
    cursor = con.cursor()

    cursor.execute(
        "SELECT id, status FROM complaints WHERE id = %s",
        (complaint_id,)
    )

    print("Updated Record:", cursor.fetchone())

    cursor.close()
    con.close()

    print("\n========== ALL TESTS COMPLETED ==========")

except mysql.connector.Error as error:
    print("MYSQL ERROR:", error)

except requests.exceptions.ConnectionError:
    print("FLASK ERROR: Start your Flask server using python app.py")

except requests.exceptions.RequestException as error:
    print("API ERROR:", error)