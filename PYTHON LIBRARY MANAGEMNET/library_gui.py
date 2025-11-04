import tkinter as tk
import ttkbootstrap as ttk
from ttkbootstrap.constants import *
from ttkbootstrap.dialogs import Messagebox
import sqlite3
import datetime

# --- Database Backend ---

DB_FILE = "library.db"

def connect_db():
    """Establishes a connection to the SQLite database."""
    return sqlite3.connect(DB_FILE)

def setup_database():
    """Creates the necessary tables if they don't already exist."""
    conn = connect_db()
    cursor = conn.cursor()
    cursor.execute('''
    CREATE TABLE IF NOT EXISTS Books (
        BookID INTEGER PRIMARY KEY AUTOINCREMENT,
        Title TEXT NOT NULL, Author TEXT NOT NULL,
        Genre TEXT, Quantity INTEGER NOT NULL CHECK(Quantity >= 0)
    );
    ''')
    cursor.execute('''
    CREATE TABLE IF NOT EXISTS Members (
        MemberID INTEGER PRIMARY KEY AUTOINCREMENT,
        Name TEXT NOT NULL, Email TEXT NOT NULL UNIQUE
    );
    ''')
    cursor.execute('''
    CREATE TABLE IF NOT EXISTS Checkouts (
        CheckoutID INTEGER PRIMARY KEY AUTOINCREMENT,
        BookID INTEGER, MemberID INTEGER,
        CheckoutDate TEXT NOT NULL, DueDate TEXT NOT NULL,
        ReturnDate TEXT,
        FOREIGN KEY (BookID) REFERENCES Books(BookID),
        FOREIGN KEY (MemberID) REFERENCES Members(MemberID)
    );
    ''')
    conn.commit()
    conn.close()

# --- Dashboard DB Function ---
def get_dashboard_stats_db():
    """Fetches statistics for the dashboard."""
    conn = connect_db()
    cursor = conn.cursor()
    today = datetime.date.today().isoformat()
    
    try:
        cursor.execute("SELECT SUM(Quantity) FROM Books")
        total_books = cursor.fetchone()[0] or 0
        
        cursor.execute("SELECT COUNT(MemberID) FROM Members")
        total_members = cursor.fetchone()[0] or 0
        
        cursor.execute("SELECT COUNT(CheckoutID) FROM Checkouts WHERE ReturnDate IS NULL")
        on_loan = cursor.fetchone()[0] or 0
        
        cursor.execute("SELECT COUNT(CheckoutID) FROM Checkouts WHERE ReturnDate IS NULL AND DueDate < ?", (today,))
        overdue = cursor.fetchone()[0] or 0
        
        return {
            "total_books": total_books,
            "total_members": total_members,
            "on_loan": on_loan,
            "overdue": overdue
        }
    except sqlite3.Error as e:
        Messagebox.show_error(title="Database Error", message=f"Could not fetch dashboard stats: {e}")
        return None
    finally:
        if conn:
            conn.close()

# --- Book DB Functions ---
def add_book_db(title, author, genre, quantity):
    try:
        conn = connect_db()
        cursor = conn.cursor()
        cursor.execute("INSERT INTO Books (Title, Author, Genre, Quantity) VALUES (?, ?, ?, ?)",
                       (title, author, genre, quantity))
        conn.commit()
        return True
    except sqlite3.Error as e:
        Messagebox.show_error(title="Database Error", message=f"An error occurred: {e}")
        return False
    finally:
        if conn:
            conn.close()

def search_books_db(term):
    conn = connect_db()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM Books WHERE Title LIKE ? OR Author LIKE ?", 
                   (f'%{term}%', f'%{term}%'))
    results = cursor.fetchall()
    conn.close()
    return results

def get_all_books_db():
    conn = connect_db()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM Books ORDER BY Title")
    results = cursor.fetchall()
    conn.close()
    return results

# --- Member DB Functions ---
def add_member_db(name, email):
    try:
        conn = connect_db()
        cursor = conn.cursor()
        cursor.execute("INSERT INTO Members (Name, Email) VALUES (?, ?)", (name, email))
        conn.commit()
        return True
    except sqlite3.IntegrityError:
        Messagebox.show_warning(title="Input Error", message=f"Email '{email}' already exists.")
        return False
    except sqlite3.Error as e:
        Messagebox.show_error(title="Database Error", message=f"An error occurred: {e}")
        return False
    finally:
        if conn:
            conn.close()

def get_all_members_db():
    conn = connect_db()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM Members ORDER BY Name")
    results = cursor.fetchall()
    conn.close()
    return results

# --- Checkout/Transaction DB Functions ---
def checkout_book_db(book_id, member_id):
    conn = connect_db()
    cursor = conn.cursor()
    try:
        conn.execute("BEGIN TRANSACTION;")
        cursor.execute("SELECT Quantity FROM Books WHERE BookID = ?", (book_id,))
        book_result = cursor.fetchone()
        if book_result is None:
            Messagebox.show_error(title="Error", message=f"Book with ID {book_id} not found.")
            conn.rollback()
            return False
        if book_result[0] <= 0:
            Messagebox.show_warning(title="Error", message="Book is out of stock.")
            conn.rollback()
            return False
        cursor.execute("SELECT * FROM Members WHERE MemberID = ?", (member_id,))
        if cursor.fetchone() is None:
            Messagebox.show_error(title="Error", message=f"Member with ID {member_id} not found.")
            conn.rollback()
            return False
        cursor.execute("UPDATE Books SET Quantity = Quantity - 1 WHERE BookID = ?", (book_id,))
        checkout_date = datetime.date.today()
        due_date = checkout_date + datetime.timedelta(days=14)
        cursor.execute('''
        INSERT INTO Checkouts (BookID, MemberID, CheckoutDate, DueDate) 
        VALUES (?, ?, ?, ?)
        ''', (book_id, member_id, checkout_date.isoformat(), due_date.isoformat()))
        conn.commit()
        Messagebox.show_info(title="Success", message="Book checked out successfully.")
        return True
    except sqlite3.Error as e:
        conn.rollback()
        Messagebox.show_error(title="Database Error", message=f"Transaction failed: {e}")
        return False
    finally:
        if conn:
            conn.close()

def return_book_db(checkout_id):
    conn = connect_db()
    cursor = conn.cursor()
    try:
        conn.execute("BEGIN TRANSACTION;")
        cursor.execute("SELECT BookID, ReturnDate FROM Checkouts WHERE CheckoutID = ?", (checkout_id,))
        checkout_data = cursor.fetchone()
        if checkout_data is None:
            Messagebox.show_error(title="Error", message=f"Checkout ID {checkout_id} not found.")
            conn.rollback()
            return False
        if checkout_data[1] is not None:
            Messagebox.show_warning(title="Error", message="This book has already been returned.")
            conn.rollback()
            return False
        book_id = checkout_data[0]
        return_date = datetime.date.today().isoformat()
        cursor.execute("UPDATE Checkouts SET ReturnDate = ? WHERE CheckoutID = ?", (return_date, checkout_id))
        cursor.execute("UPDATE Books SET Quantity = Quantity + 1 WHERE BookID = ?", (book_id,))
        conn.commit()
        Messagebox.show_info(title="Success", message="Book returned successfully.")
        return True
    except sqlite3.Error as e:
        conn.rollback()
        Messagebox.show_error(title="Database Error", message=f"Transaction failed: {e}")
        return False
    finally:
        if conn:
            conn.close()

def get_active_checkouts_db():
    conn = connect_db()
    cursor = conn.cursor()
    cursor.execute('''
    SELECT c.CheckoutID, b.Title, m.Name, c.CheckoutDate, c.DueDate
    FROM Checkouts c
    JOIN Books b ON c.BookID = b.BookID
    JOIN Members m ON c.MemberID = m.MemberID
    WHERE c.ReturnDate IS NULL ORDER BY c.DueDate;
    ''')
    results = cursor.fetchall()
    conn.close()
    return results

def get_overdue_books_db():
    today = datetime.date.today().isoformat()
    conn = connect_db()
    cursor = conn.cursor()
    cursor.execute('''
    SELECT c.CheckoutID, m.Name, b.Title, c.DueDate
    FROM Checkouts c
    JOIN Books b ON c.BookID = b.BookID
    JOIN Members m ON c.MemberID = m.MemberID
    WHERE c.ReturnDate IS NULL AND c.DueDate < ? ORDER BY c.DueDate;
    ''', (today,))
    results = cursor.fetchall()
    conn.close()
    return results

# --- GUI Application ---

class LibraryApp(ttk.Window):
    """Main application class."""
    def __init__(self):
        super().__init__(themename="lumen")
        self.title("Library Management System")
        self.geometry("900x700")

        container = ttk.Frame(self, padding=10)
        container.pack(side="top", fill="both", expand=True)
        container.grid_rowconfigure(0, weight=1)
        container.grid_columnconfigure(0, weight=1)

        self.frames = {}
        for F in (DashboardPage, BookPage, MemberPage, CheckoutPage, OverduePage):
            page_name = F.__name__
            frame = F(parent=container, controller=self)
            self.frames[page_name] = frame
            frame.grid(row=0, column=0, sticky="nsew")

        self.show_frame("DashboardPage")

    def show_frame(self, page_name):
        """Show a frame for the given page name."""
        frame = self.frames[page_name]
        if hasattr(frame, "refresh_data"):
            frame.refresh_data()
        frame.tkraise()

# --- Dashboard Page ---

class DashboardPage(ttk.Frame):
    """Home Page - Interactive dashboard."""
    def __init__(self, parent, controller):
        super().__init__(parent)
        self.controller = controller
        
        ttk.Label(self, text="Library Dashboard", font=("Arial", 28, "bold"), bootstyle=PRIMARY).pack(pady=20)

        stats_frame = ttk.Frame(self)
        stats_frame.pack(pady=20, fill="x", anchor="center")
        stats_frame.columnconfigure((0,1,2,3), weight=1) # Use tuple for multiple cols

        self.books_card = self.create_stat_card(stats_frame, "Total Books", "0")
        self.books_card.grid(row=0, column=0, padx=10, pady=10, sticky="nsew")
        
        self.members_card = self.create_stat_card(stats_frame, "Total Members", "0")
        self.members_card.grid(row=0, column=1, padx=10, pady=10, sticky="nsew")
        
        self.loan_card = self.create_stat_card(stats_frame, "Books on Loan", "0")
        self.loan_card.grid(row=0, column=2, padx=10, pady=10, sticky="nsew")
        
        self.overdue_card = self.create_stat_card(stats_frame, "Books Overdue", "0", DANGER)
        self.overdue_card.grid(row=0, column=3, padx=10, pady=10, sticky="nsew")

        nav_frame = ttk.Frame(self)
        nav_frame.pack(pady=40)
        
        btn_books = ttk.Button(nav_frame, text="Manage Books", command=lambda: controller.show_frame("BookPage"), bootstyle="primary-outline", width=20, padding=10)
        btn_books.grid(row=0, column=0, padx=15, pady=10)
        
        btn_members = ttk.Button(nav_frame, text="Manage Members", command=lambda: controller.show_frame("MemberPage"), bootstyle="primary-outline", width=20, padding=10)
        btn_members.grid(row=0, column=1, padx=15, pady=10)
        
        btn_checkouts = ttk.Button(nav_frame, text="Manage Checkouts", command=lambda: controller.show_frame("CheckoutPage"), bootstyle="success-outline", width=20, padding=10)
        btn_checkouts.grid(row=1, column=0, padx=15, pady=10)
        
        btn_overdue = ttk.Button(nav_frame, text="View Overdue", command=lambda: controller.show_frame("OverduePage"), bootstyle="danger-outline", width=20, padding=10)
        btn_overdue.grid(row=1, column=1, padx=15, pady=10)

        btn_refresh = ttk.Button(self, text="Refresh Stats", command=self.refresh_data, bootstyle="info")
        btn_refresh.pack(pady=20)

    def create_stat_card(self, parent, title, value, style=PRIMARY):
        """Helper function to create a styled stat card."""
        card = ttk.Frame(parent, padding=20, bootstyle="light")
        
        value_label = ttk.Label(card, text=value, font=("Arial", 36, "bold"), bootstyle=style)
        value_label.pack(pady=10)
        
        title_label = ttk.Label(card, text=title, font=("Arial", 14), bootstyle="secondary")
        title_label.pack()
        
        card.value_label = value_label
        return card

    def refresh_data(self):
        """Fetches new stats and updates the dashboard cards."""
        stats = get_dashboard_stats_db()
        if stats:
            self.books_card.value_label.config(text=stats["total_books"])
            self.members_card.value_label.config(text=stats["total_members"])
            self.loan_card.value_label.config(text=stats["on_loan"])
            self.overdue_card.value_label.config(text=stats["overdue"])
            
            if stats["overdue"] > 0:
                self.overdue_card.value_label.config(bootstyle=DANGER)
            else:
                self.overdue_card.value_label.config(bootstyle=SUCCESS)

# --- Book Page ---

class BookPage(ttk.Frame):
    """Page for managing books."""
    def __init__(self, parent, controller):
        super().__init__(parent, padding=10)
        self.controller = controller

        form_frame = ttk.LabelFrame(self, text="Add New Book", padding=15)
        form_frame.pack(fill="x", padx=10, pady=10)

        ttk.Label(form_frame, text="Title:").grid(row=0, column=0, padx=5, pady=5, sticky="w")
        self.title_entry = ttk.Entry(form_frame, width=40)
        self.title_entry.grid(row=0, column=1, padx=5, pady=5)
        
        ttk.Label(form_frame, text="Author:").grid(row=0, column=2, padx=5, pady=5, sticky="w")
        self.author_entry = ttk.Entry(form_frame, width=40)
        self.author_entry.grid(row=0, column=3, padx=5, pady=5)
        
        ttk.Label(form_frame, text="Genre:").grid(row=1, column=0, padx=5, pady=5, sticky="w")
        self.genre_entry = ttk.Entry(form_frame, width=40)
        self.genre_entry.grid(row=1, column=1, padx=5, pady=5)
        
        ttk.Label(form_frame, text="Quantity:").grid(row=1, column=2, padx=5, pady=5, sticky="w")
        self.qty_entry = ttk.Entry(form_frame, width=10)
        self.qty_entry.grid(row=1, column=3, padx=5, pady=5, sticky="w")
        
        add_btn = ttk.Button(form_frame, text="Add Book", command=self.add_book, bootstyle=SUCCESS)
        add_btn.grid(row=1, column=4, padx=10, pady=5)

        search_frame = ttk.LabelFrame(self, text="Search Books", padding=15)
        search_frame.pack(fill="x", padx=10, pady=5)
        
        ttk.Label(search_frame, text="Search Term:").pack(side=LEFT, padx=5)
        self.search_entry = ttk.Entry(search_frame, width=50)
        self.search_entry.pack(side=LEFT, padx=5, fill="x", expand=True)
        
        search_btn = ttk.Button(search_frame, text="Search", command=self.search_books, bootstyle=PRIMARY)
        search_btn.pack(side=LEFT, padx=5)
        
        clear_btn = ttk.Button(search_frame, text="Show All", command=self.refresh_data, bootstyle="secondary-outline")
        clear_btn.pack(side=LEFT, padx=5)

        list_frame = ttk.Frame(self)
        list_frame.pack(fill="both", expand=True, padx=10, pady=10)
        
        cols = ("BookID", "Title", "Author", "Genre", "Quantity")
        self.tree = ttk.Treeview(list_frame, columns=cols, show='headings', bootstyle=PRIMARY)
        
        for col in cols:
            self.tree.heading(col, text=col)
        self.tree.column("BookID", width=60, anchor=CENTER)
        self.tree.column("Title", width=250)
        self.tree.column("Author", width=250)
        self.tree.column("Genre", width=100)
        self.tree.column("Quantity", width=80, anchor=CENTER)

        scrollbar = ttk.Scrollbar(list_frame, orient=VERTICAL, command=self.tree.yview, bootstyle="round")
        self.tree.configure(yscroll=scrollbar.set)
        scrollbar.pack(side=RIGHT, fill=Y)
        self.tree.pack(side=LEFT, fill="both", expand=True)

        btn_home = ttk.Button(self, text="Back to Dashboard", command=lambda: controller.show_frame("DashboardPage"), bootstyle="info-outline")
        btn_home.pack(pady=10)
        
    def refresh_data(self):
        self.populate_tree(get_all_books_db())
        self.search_entry.delete(0, END)

    def populate_tree(self, books):
        for row in self.tree.get_children():
            self.tree.delete(row)
        for book in books:
            self.tree.insert("", END, values=book)

    def add_book(self):
        title, author, genre = self.title_entry.get(), self.author_entry.get(), self.genre_entry.get()
        qty_str = self.qty_entry.get()
        
        if not title or not author or not qty_str:
            Messagebox.show_warning("Input Error", "Title, Author, and Quantity are required.")
            return
        
        try:
            # --- THIS IS THE VALIDATION ---
            quantity = int(qty_str)
            if quantity < 0:
                Messagebox.show_error("Input Error", "Quantity cannot be negative.")
                return
        except ValueError:
            # --- THIS IS THE FIX YOU'RE SEEING ---
            Messagebox.show_error("Input Error", "Quantity must be a valid number.")
            return
            
        if add_book_db(title, author, genre, quantity):
            Messagebox.show_info("Success", "Book added successfully.")
            self.title_entry.delete(0, END); self.author_entry.delete(0, END)
            self.genre_entry.delete(0, END); self.qty_entry.delete(0, END)
            self.refresh_data()

    def search_books(self):
        term = self.search_entry.get()
        if not term:
            Messagebox.show_warning("Input Error", "Please enter a search term.")
            return
        results = search_books_db(term)
        if not results:
            Messagebox.show_info("No Results", "No books found matching that term.")
        self.populate_tree(results)

# --- Member Page ---

class MemberPage(ttk.Frame):
    def __init__(self, parent, controller):
        super().__init__(parent, padding=10)
        self.controller = controller
        
        form_frame = ttk.LabelFrame(self, text="Add New Member", padding=15)
        form_frame.pack(fill="x", padx=10, pady=10)

        ttk.Label(form_frame, text="Name:").grid(row=0, column=0, padx=5, pady=5, sticky="w")
        self.name_entry = ttk.Entry(form_frame, width=40)
        self.name_entry.grid(row=0, column=1, padx=5, pady=5)
        
        ttk.Label(form_frame, text="Email:").grid(row=0, column=2, padx=5, pady=5, sticky="w")
        self.email_entry = ttk.Entry(form_frame, width=40)
        self.email_entry.grid(row=0, column=3, padx=5, pady=5)
        
        add_btn = ttk.Button(form_frame, text="Add Member", command=self.add_member, bootstyle=SUCCESS)
        add_btn.grid(row=0, column=4, padx=20, pady=5)

        list_frame = ttk.LabelFrame(self, text="All Members", padding=15)
        list_frame.pack(fill="both", expand=True, padx=10, pady=10)
        
        cols = ("MemberID", "Name", "Email")
        self.tree = ttk.Treeview(list_frame, columns=cols, show='headings', bootstyle=PRIMARY)
        for col in cols: self.tree.heading(col, text=col)
        self.tree.column("MemberID", width=100, anchor=CENTER)
        self.tree.column("Name", width=300); self.tree.column("Email", width=300)

        scrollbar = ttk.Scrollbar(list_frame, orient=VERTICAL, command=self.tree.yview, bootstyle="round")
        self.tree.configure(yscroll=scrollbar.set)
        scrollbar.pack(side=RIGHT, fill=Y)
        self.tree.pack(side=LEFT, fill="both", expand=True)

        btn_home = ttk.Button(self, text="Back to Dashboard", command=lambda: controller.show_frame("DashboardPage"), bootstyle="info-outline")
        btn_home.pack(pady=10)

    def refresh_data(self):
        for row in self.tree.get_children(): self.tree.delete(row)
        for member in get_all_members_db(): self.tree.insert("", END, values=member)

    def add_member(self):
        name, email = self.name_entry.get(), self.email_entry.get()
        if not name or not email:
            Messagebox.show_warning("Input Error", "Name and Email are required.")
            return
        if add_member_db(name, email):
            Messagebox.show_info("Success", "Member added successfully.")
            self.name_entry.delete(0, END); self.email_entry.delete(0, END)
            self.refresh_data()

# --- Checkout Page ---

class CheckoutPage(ttk.Frame):
    def __init__(self, parent, controller):
        super().__init__(parent, padding=10)
        self.controller = controller
        
        action_frame = ttk.Frame(self)
        action_frame.pack(fill="x", padx=10, pady=10)

        checkout_frame = ttk.LabelFrame(action_frame, text="Checkout Book", padding=15)
        checkout_frame.pack(side=LEFT, padx=5, pady=5, fill="x", expand=True)
        
        ttk.Label(checkout_frame, text="Book ID:").grid(row=0, column=0, padx=5, pady=5, sticky="w")
        self.book_id_entry = ttk.Entry(checkout_frame)
        self.book_id_entry.grid(row=0, column=1, padx=5, pady=5)
        
        ttk.Label(checkout_frame, text="Member ID:").grid(row=1, column=0, padx=5, pady=5, sticky="w")
        self.member_id_entry = ttk.Entry(checkout_frame)
        self.member_id_entry.grid(row=1, column=1, padx=5, pady=5)
        
        checkout_btn = ttk.Button(checkout_frame, text="Checkout", command=self.checkout_book, bootstyle=SUCCESS)
        checkout_btn.grid(row=2, column=0, columnspan=2, pady=10)

        return_frame = ttk.LabelFrame(action_frame, text="Return Book", padding=15)
        return_frame.pack(side=RIGHT, padx=5, pady=5, fill="x", expand=True)
        
        ttk.Label(return_frame, text="Checkout ID:").grid(row=0, column=0, padx=5, pady=5, sticky="w")
        self.checkout_id_entry = ttk.Entry(return_frame)
        self.checkout_id_entry.grid(row=0, column=1, padx=5, pady=5)
        
        return_btn = ttk.Button(return_frame, text="Return", command=self.return_book, bootstyle=PRIMARY)
        return_btn.grid(row=2, column=0, columnspan=2, pady=10)
        
        list_frame = ttk.LabelFrame(self, text="Active Checkouts (Not Returned)", padding=15)
        list_frame.pack(fill="both", expand=True, padx=10, pady=10)
        
        cols = ("CheckoutID", "Book Title", "Member Name", "Checkout Date", "Due Date")
        self.tree = ttk.Treeview(list_frame, columns=cols, show='headings', bootstyle=PRIMARY)
        for col in cols: self.tree.heading(col, text=col)
        self.tree.column("CheckoutID", width=80, anchor=CENTER)
        self.tree.column("Book Title", width=250); self.tree.column("Member Name", width=200)
        self.tree.column("Checkout Date", width=100); self.tree.column("Due Date", width=100)

        scrollbar = ttk.Scrollbar(list_frame, orient=VERTICAL, command=self.tree.yview, bootstyle="round")
        self.tree.configure(yscroll=scrollbar.set)
        scrollbar.pack(side=RIGHT, fill=Y)
        self.tree.pack(side=LEFT, fill="both", expand=True)

        btn_home = ttk.Button(self, text="Back to Dashboard", command=lambda: controller.show_frame("DashboardPage"), bootstyle="info-outline")
        btn_home.pack(pady=10)

    def refresh_data(self):
        for row in self.tree.get_children(): self.tree.delete(row)
        for checkout in get_active_checkouts_db(): self.tree.insert("", END, values=checkout)
            
    def checkout_book(self):
        book_id_str = self.book_id_entry.get()
        member_id_str = self.member_id_entry.get()
        
        if not book_id_str or not member_id_str:
            Messagebox.show_warning("Input Error", "Book ID and Member ID are required.")
            return
        
        try:
            book_id = int(book_id_str)
            member_id = int(member_id_str)
        except ValueError:
            Messagebox.show_error("Input Error", "Book ID and Member ID must be valid numbers.")
            return
            
        if checkout_book_db(book_id, member_id):
            self.book_id_entry.delete(0, END); self.member_id_entry.delete(0, END)
            self.refresh_data()
            self.controller.frames["BookPage"].refresh_data()
            
    def return_book(self):
        checkout_id_str = self.checkout_id_entry.get()
        
        if not checkout_id_str:
            Messagebox.show_warning("Input Error", "Checkout ID is required.")
            return

        try:
            checkout_id = int(checkout_id_str)
        except ValueError:
            Messagebox.show_error("Input Error", "Checkout ID must be a valid number.")
            return
            
        if return_book_db(checkout_id):
            self.checkout_id_entry.delete(0, END)
            self.refresh_data()
            self.controller.frames["BookPage"].refresh_data()

# --- Overdue Page ---

class OverduePage(ttk.Frame):
    def __init__(self, parent, controller):
        super().__init__(parent, padding=10)
        self.controller = controller
        
        ttk.Label(self, text="Overdue Books", font=("Arial", 24, "bold"), bootstyle=DANGER).pack(pady=20)
        
        list_frame = ttk.Frame(self)
        list_frame.pack(fill="both", expand=True, padx=10, pady=10)
        
        cols = ("CheckoutID", "Member Name", "Book Title", "Due Date")
        self.tree = ttk.Treeview(list_frame, columns=cols, show='headings', bootstyle=DANGER)
        for col in cols: self.tree.heading(col, text=col)
        self.tree.column("CheckoutID", width=80, anchor=CENTER)
        self.tree.column("Member Name", width=250); self.tree.column("Book Title", width=300)
        self.tree.column("Due Date", width=120)

        scrollbar = ttk.Scrollbar(list_frame, orient=VERTICAL, command=self.tree.yview, bootstyle="round")
        self.tree.configure(yscroll=scrollbar.set)
        scrollbar.pack(side=RIGHT, fill=Y)
        self.tree.pack(side=LEFT, fill="both", expand=True)

        button_frame = ttk.Frame(self)
        button_frame.pack(pady=10)
        
        btn_refresh = ttk.Button(button_frame, text="Refresh List", command=self.refresh_data, bootstyle="info")
        btn_refresh.pack(side=LEFT, padx=20)
        
        btn_home = ttk.Button(button_frame, text="Back to Dashboard", command=lambda: controller.show_frame("DashboardPage"), bootstyle="info-outline")
        btn_home.pack(side=RIGHT, padx=20)

    def refresh_data(self):
        for row in self.tree.get_children(): self.tree.delete(row)
        results = get_overdue_books_db()
        if not results:
            Messagebox.show_info("All Clear!", "No overdue books found.")
        for item in results:
            self.tree.insert("", END, values=item)

# --- Program Entry Point ---
if __name__ == "__main__":
    setup_database() # Create tables if they don't exist
    app = LibraryApp()
    app.mainloop()