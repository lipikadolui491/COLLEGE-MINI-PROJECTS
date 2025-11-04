import sqlite3
import datetime

# Database file name
DB_FILE = "library.db"

def connect_db():
    """Establishes a connection to the SQLite database."""
    return sqlite3.connect(DB_FILE)

def setup_database():
    """Creates the necessary tables if they don't already exist."""
    conn = connect_db()
    cursor = conn.cursor()
    
    # Create Books table
    cursor.execute('''
    CREATE TABLE IF NOT EXISTS Books (
        BookID INTEGER PRIMARY KEY AUTOINCREMENT,
        Title TEXT NOT NULL,
        Author TEXT NOT NULL,
        Genre TEXT,
        Quantity INTEGER NOT NULL CHECK(Quantity >= 0)
    );
    ''')
    
    # Create Members table
    cursor.execute('''
    CREATE TABLE IF NOT EXISTS Members (
        MemberID INTEGER PRIMARY KEY AUTOINCREMENT,
        Name TEXT NOT NULL,
        Email TEXT NOT NULL UNIQUE
    );
    ''')
    
    # Create Checkouts table
    cursor.execute('''
    CREATE TABLE IF NOT EXISTS Checkouts (
        CheckoutID INTEGER PRIMARY KEY AUTOINCREMENT,
        BookID INTEGER,
        MemberID INTEGER,
        CheckoutDate TEXT NOT NULL,
        DueDate TEXT NOT NULL,
        ReturnDate TEXT,
        FOREIGN KEY (BookID) REFERENCES Books(BookID),
        FOREIGN KEY (MemberID) REFERENCES Members(MemberID)
    );
    ''')
    
    conn.commit()
    conn.close()
    print("Database setup complete.")

# --- Book Management Functions ---

def add_book():
    """Adds a new book to the Books table."""
    title = input("Enter title: ")
    author = input("Enter author: ")
    genre = input("Enter genre: ")
    try:
        quantity = int(input("Enter quantity: "))
    except ValueError:
        print("Invalid quantity. Please enter a number.")
        return
        
    conn = connect_db()
    cursor = conn.cursor()
    try:
        cursor.execute("INSERT INTO Books (Title, Author, Genre, Quantity) VALUES (?, ?, ?, ?)",
                       (title, author, genre, quantity))
        conn.commit()
        print(f"Success: Book '{title}' added.")
    except sqlite3.Error as e:
        print(f"An error occurred: {e}")
    finally:
        conn.close()

def search_books():
    """Searches for books by title or author."""
    term = input("Enter search term (title or author): ")
    conn = connect_db()
    cursor = conn.cursor()
    
    cursor.execute("SELECT * FROM Books WHERE Title LIKE ? OR Author LIKE ?", 
                   (f'%{term}%', f'%{term}%'))
    
    results = cursor.fetchall()
    conn.close()
    
    if not results:
        print("No books found.")
        return
        
    print("\n--- Search Results ---")
    for book in results:
        print(f"ID: {book[0]}, Title: {book[1]}, Author: {book[2]}, Genre: {book[3]}, Quantity: {book[4]}")

# --- Member Management Functions ---

def add_member():
    """Adds a new member to the Members table."""
    name = input("Enter member name: ")
    email = input("Enter member email: ")
    
    conn = connect_db()
    cursor = conn.cursor()
    try:
        cursor.execute("INSERT INTO Members (Name, Email) VALUES (?, ?)", (name, email))
        conn.commit()
        print(f"Success: Member '{name}' added.")
    except sqlite3.IntegrityError:
        print(f"Error: Email '{email}' already exists.")
    except sqlite3.Error as e:
        print(f"An error occurred: {e}")
    finally:
        conn.close()

def view_members():
    """Displays all members."""
    conn = connect_db()
    cursor = conn.cursor()
    
    cursor.execute("SELECT * FROM Members")
    results = cursor.fetchall()
    conn.close()
    
    if not results:
        print("No members found.")
        return
        
    print("\n--- Library Members ---")
    for member in results:
        print(f"ID: {member[0]}, Name: {member[1]}, Email: {member[2]}")

# --- Transaction Functions (The Core DBMS Logic) ---

def checkout_book():
    """
    Checks out a book to a member. This is a TRANSACTION.
    It involves two steps:
    1. Decrementing the book quantity.
    2. Creating a new record in the Checkouts table.
    Both must succeed or fail together.
    """
    try:
        book_id = int(input("Enter Book ID to check out: "))
        member_id = int(input("Enter Member ID: "))
    except ValueError:
        print("Invalid ID. Please enter numbers.")
        return

    conn = connect_db()
    cursor = conn.cursor()
    
    try:
        # Start a transaction
        conn.execute("BEGIN TRANSACTION;")

        # 1. Check if book is available
        cursor.execute("SELECT Quantity FROM Books WHERE BookID = ?", (book_id,))
        book_result = cursor.fetchone()
        
        if book_result is None:
            print(f"Error: Book with ID {book_id} not found.")
            conn.rollback()
            return
            
        current_quantity = book_result[0]
        if current_quantity <= 0:
            print("Error: Book is out of stock.")
            conn.rollback()
            return

        # 2. Check if member exists
        cursor.execute("SELECT * FROM Members WHERE MemberID = ?", (member_id,))
        if cursor.fetchone() is None:
            print(f"Error: Member with ID {member_id} not found.")
            conn.rollback()
            return

        # 3. Update book quantity
        cursor.execute("UPDATE Books SET Quantity = Quantity - 1 WHERE BookID = ?", (book_id,))
        
        # 4. Create checkout record
        checkout_date = datetime.date.today()
        due_date = checkout_date + datetime.timedelta(days=14)
        
        cursor.execute('''
        INSERT INTO Checkouts (BookID, MemberID, CheckoutDate, DueDate) 
        VALUES (?, ?, ?, ?)
        ''', (book_id, member_id, checkout_date.isoformat(), due_date.isoformat()))
        
        # If all steps succeeded, commit the transaction
        conn.commit()
        print(f"Success: Book ID {book_id} checked out to Member ID {member_id}.")

    except sqlite3.Error as e:
        # If any step failed, roll back all changes
        conn.rollback()
        print(f"An error occurred. Transaction rolled back: {e}")
    finally:
        conn.close()

def return_book():
    """Returns a book and updates its quantity."""
    try:
        checkout_id = int(input("Enter Checkout ID (from the checkout record): "))
    except ValueError:
        print("Invalid ID. Please enter a number.")
        return

    conn = connect_db()
    cursor = conn.cursor()
    
    try:
        conn.execute("BEGIN TRANSACTION;")

        # 1. Find the checkout record and check if it's already returned
        cursor.execute("SELECT BookID, ReturnDate FROM Checkouts WHERE CheckoutID = ?", (checkout_id,))
        checkout_data = cursor.fetchone()
        
        if checkout_data is None:
            print(f"Error: Checkout ID {checkout_id} not found.")
            conn.rollback()
            return
        
        if checkout_data[1] is not None:
            print("Error: This book has already been returned.")
            conn.rollback()
            return
            
        book_id = checkout_data[0]
        
        # 2. Mark the book as returned
        return_date = datetime.date.today().isoformat()
        cursor.execute("UPDATE Checkouts SET ReturnDate = ? WHERE CheckoutID = ?", (return_date, checkout_id))
        
        # 3. Increment the book's quantity
        cursor.execute("UPDATE Books SET Quantity = Quantity + 1 WHERE BookID = ?", (book_id,))
        
        conn.commit()
        print(f"Success: Book (Checkout ID: {checkout_id}) returned.")
        
    except sqlite3.Error as e:
        conn.rollback()
        print(f"An error occurred. Transaction rolled back: {e}")
    finally:
        conn.close()

def view_overdue_books():
    """Finds all checked-out books that are past their due date."""
    today = datetime.date.today().isoformat()
    
    conn = connect_db()
    cursor = conn.cursor()
    
    # Selects checkouts that are not returned (ReturnDate IS NULL)
    # AND where the DueDate is before today.
    # It joins tables to get useful names.
    cursor.execute('''
    SELECT 
        c.CheckoutID, 
        m.Name, 
        b.Title, 
        c.DueDate
    FROM Checkouts c
    JOIN Books b ON c.BookID = b.BookID
    JOIN Members m ON c.MemberID = m.MemberID
    WHERE c.ReturnDate IS NULL AND c.DueDate < ?
    ORDER BY c.DueDate;
    ''', (today,))
    
    results = cursor.fetchall()
    conn.close()
    
    if not results:
        print("\nNo overdue books.")
        return
        
    print("\n--- Overdue Books ---")
    for item in results:
        print(f"Checkout ID: {item[0]}, Member: {item[1]}, Book: {item[2]}, Due: {item[3]}")

# --- Main Menu UI ---

def main_menu():
    """Displays the main command-line interface menu."""
    while True:
        print("\n--- Library Management System ---")
        print("1. Add New Book")
        print("2. Add New Member")
        print("3. Search for a Book")
        print("4. View All Members")
        print("5. Check Out Book")
        print("6. Return Book")
        print("7. View Overdue Books")
        print("8. Exit")
        
        choice = input("Enter your choice (1-8): ")
        
        if choice == '1':
            add_book()
        elif choice == '2':
            add_member()
        elif choice == '3':
            search_books()
        elif choice == '4':
            view_members()
        elif choice == '5':
            checkout_book()
        elif choice == '6':
            return_book()
        elif choice == '7':
            view_overdue_books()
        elif choice == '8':
            print("Goodbye!")
            break
        else:
            print("Invalid choice. Please enter a number between 1 and 8.")

# --- Program Entry Point ---

if __name__ == "__main__":
    setup_database()  # Create tables if they don't exist
    main_menu()       # Run the application