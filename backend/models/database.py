###########################
# Database operations #
###########################

import sqlite3 
from config import DB_NAME 

def getdb() :
    # Open a connection to the database #
    conn = sqlite3.connect(DB_NAME)
    conn.execute("PRAGMA foreign_keys = ON")
    return conn